"""Tests for Section 3: Local stdio MCP server tools, workspace isolation, async jobs, and core CLI independence."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from cliptorx import cli, common, mcp_server
from cliptorx.common import Problem


def _tool_payload(res):
    if getattr(res, "structuredContent", None) is not None:
        sc = res.structuredContent
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc.keys()) == {"result"} else sc
    text = res.content[0].text
    return json.loads(text)


def _make_sample_gameplay(path: Path, dur: float = 16.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={dur}",
            "-vf", "hue=h='if(between(t,4,12),100*sin(4*t),0)'",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path),
        ],
        check=True,
        timeout=60,
    )


def _tool_fn(srv, name: str):
    return srv._tool_manager.get_tool(name).fn


def test_mcp_server_registers_all_tools_and_enforces_workspace_sandbox(tmp_path):
    ws = tmp_path / "ws"
    data_dir = tmp_path / "data"
    outside = tmp_path / "forbidden"
    ws.mkdir()
    data_dir.mkdir()
    outside.mkdir()
    secret_file = outside / "private.mp4"
    secret_file.write_bytes(b"secret")

    srv = mcp_server.build_mcp_server(allowed_roots=[ws], data_dir=data_dir)
    names = {t.name for t in srv._tool_manager.list_tools()}
    expected = {
        "doctor_hardware",
        "onboard_creator",
        "manage_creator_profile",
        "inspect_video_metadata",
        "transcribe_video",
        "analyze_highlights",
        "create_job_spec",
        "start_clip_job",
        "get_job_status",
        "cancel_job",
        "resume_job",
        "edit_and_rerender_clip",
        "manage_branding",
        "validate_project",
        "manage_exports",
    }
    assert expected.issubset(names), f"Missing MCP tools: {expected - names}"

    doc = _tool_fn(srv, "doctor_hardware")()
    assert doc["ok"] is True and doc["python_modules"]["mcp"] is True

    # Workspace boundary enforcement: path escape must fail!
    with pytest.raises(Exception, match="outside authorized MCP roots"):
        _tool_fn(srv, "inspect_video_metadata")(source=str(secret_file))

    # SSRF remote guard enforced identically!
    with pytest.raises(Exception):
        _tool_fn(srv, "inspect_video_metadata")(source="http://127.0.0.1:8080/internal.mp4")

    ob = _tool_fn(srv, "onboard_creator")(
        creator_name="BetaStreamer",
        youtube="@BetaYT",
        instagram="@BetaIG",
        preferred_mode="gaming",
    )
    assert ob["ok"] is True and ob["profile"]["slug"] == "betastreamer"

    prof = _tool_fn(srv, "manage_creator_profile")(action="show")
    assert prof["ok"] is True and prof["profile"]["social_handles"]["youtube"] == "@BetaYT"


def test_mcp_async_pipeline_edit_and_exports_via_registered_tools(tmp_path):
    ws = tmp_path / "ws"
    data_dir = tmp_path / "data"
    ws.mkdir()
    data_dir.mkdir()
    vid = ws / "gta_silent.mp4"
    _make_sample_gameplay(vid, dur=16.0)

    srv = mcp_server.build_mcp_server(allowed_roots=[ws], data_dir=data_dir)
    meta = _tool_fn(srv, "inspect_video_metadata")(source=str(vid))
    assert meta["ok"] is True and meta["probe"]["width"] == 640

    spec_res = _tool_fn(srv, "create_job_spec")(
        prompt="Create 1 vertical GTA short with animated Hinglish captions and YouTube @BetaYT",
        sources=[str(vid)],
        save_path=str(ws / "job.yaml"),
    )
    assert spec_res["ok"] is True and (ws / "job.yaml").is_file()

    brand = _tool_fn(srv, "manage_branding")(
        action="create",
        name="gtakit",
        creator_name="BetaStreamer",
        youtube="@BetaYT",
    )
    assert brand["ok"] is True

    # Non-blocking async job launches in background thread and returns job_id immediately
    started = _tool_fn(srv, "start_clip_job")(
        source=str(vid),
        mode="gaming",
        clips=1,
        brain="heuristic",
        output_dir=str(ws / "out"),
    )
    assert started["ok"] is True and started["job_id"]
    jid = started["job_id"]

    job = None
    for _ in range(90):
        st = _tool_fn(srv, "get_job_status")(job_id=jid)
        assert st["ok"] is True
        job = st["job"]
        if job["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.5)

    assert job and job["status"] == "completed", f"Unexpected job status: {job}"
    pdir = Path(job["project_dir"])
    assert (pdir / "PROJECT_SUMMARY.md").is_file()

    val = _tool_fn(srv, "validate_project")(target_path=str(pdir))
    assert val["passed"] is True

    cid = job["clips"][0]["clip_id"]
    edited = _tool_fn(srv, "edit_and_rerender_clip")(
        project_dir=str(pdir),
        clip_id=cid,
        review_fixes=["move_captions_up"],
    )
    assert edited["ok"] is True and edited["mode"] == "review_fixes"

    exp = _tool_fn(srv, "manage_exports")(
        project_dir=str(pdir),
        platform="instagram_reels",
    )
    assert exp["ok"] is True and exp["summary_exists"] is True and exp["publish_tree"]


@pytest.mark.skipif(
    not (os.environ.get("CLIPTORX_LIVE_STDIO_MCP") or os.environ.get("MYCLIP_LIVE_STDIO_MCP")),
    reason="Live stdio MCP subprocess IPC requires unsandboxed Windows JobObject/pipes; set MYCLIP_LIVE_STDIO_MCP=1",
)
def test_mcp_live_stdio_subprocess_roundtrip(tmp_path):
    import anyio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    ws = tmp_path / "ws"
    data_dir = tmp_path / "data"
    outside = tmp_path / "forbidden"
    ws.mkdir()
    data_dir.mkdir()
    outside.mkdir()
    secret_file = outside / "private.mp4"
    secret_file.write_bytes(b"secret")

    vid = ws / "sample.mp4"
    _make_sample_gameplay(vid, dur=6.0)

    async def _exercise():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "cliptorx", "mcp", "--allow-dir", str(ws), "--data-dir", str(data_dir)],
            cwd=str(ws),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools_res = await session.list_tools()
                assert len(tools_res.tools) >= 15

                doc = _tool_payload(await session.call_tool("doctor_hardware", {}))
                assert doc["ok"] is True and doc["python_modules"]["mcp"] is True

                denied = await session.call_tool("inspect_video_metadata", {"source": str(secret_file)})
                assert getattr(denied, "is_error", getattr(denied, "isError", False)) is True
                assert "outside authorized mcp roots" in str(denied).lower()

                meta = _tool_payload(await session.call_tool("inspect_video_metadata", {"source": str(vid)}))
                assert meta["ok"] is True and meta["probe"]["width"] == 640

    anyio.run(_exercise)


def test_core_cli_works_without_mcp_package(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setitem(sys.modules, "mcp", None)
    monkeypatch.setitem(sys.modules, "mcp.server", None)
    monkeypatch.setitem(sys.modules, "mcp.server.mcpserver", None)
    monkeypatch.setitem(sys.modules, "mcp.server.fastmcp", None)

    rc = cli.main([
        "clip", "stream.mp4", "--prompt", "Create 2 shorts in Hinglish", "--dry-run", "--json",
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True

    with pytest.raises(Problem, match="cliptorx\\[agent\\]"):
        mcp_server._load_mcp_server_cls()
