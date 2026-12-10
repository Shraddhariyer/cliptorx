"""Regression tests for Section 4 post-render NL refinements, clip extension, BGM removal, clean exports, and pruning."""

from __future__ import annotations

import json
from pathlib import Path

from cliptorx import cli, common, mcp_server, review
from cliptorx.common import probe, run


def _make_sample_video_and_bgm(vid: Path, bgm: Path, dur: float = 28.0) -> None:
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=24:duration={dur}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={dur}",
        "-vf", "hue=h='if(between(t,4,14),120*sin(4*t),0)'",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", str(vid),
    ])
    run([
        "ffmpeg", "-y", "-v", "error", "-nostdin",
        "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=44100:duration={dur}",
        "-c:a", "aac", "-b:a", "96k", str(bgm),
    ])


def test_parse_all_eleven_nl_refinement_instructions():
    cases = [
        ("Make the captions smaller.", lambda r: r["overrides"]["cap_size"] < 82),
        ("Remove unnecessary zoom effects.", lambda r: r["overrides"]["punch_zoom"] is False and r["overrides"]["max_zooms"] == 0),
        ("Make the editing more professional.", lambda r: r["overrides"]["editing_style"] == "minimal" and r["overrides"]["cap_preset"] == "pill"),
        ("Keep both speakers visible.", lambda r: r["overrides"]["layout"] == "duo"),
        ("Preserve the presentation slides.", lambda r: r["overrides"]["layout"] == "blur" and r["overrides"]["preserve_full_frame"] is True),
        ("Remove the background music.", lambda r: r["overrides"]["bgm"] == ""),
        ("Change the watermark position to bottom-left.", lambda r: r["overrides"]["watermark_pos"] == "bottom-left"),
        ("Add my Instagram @test_ig and YouTube @TestYT handles.", lambda r: r["overrides"]["social_handles"] == {"instagram": "@test_ig", "youtube": "@TestYT"}),
        ("Generate a clean version without captions.", lambda r: r["overrides"]["export_clean"] is True),
        ("Extend the clip to preserve the complete explanation.", lambda r: r["extend_delta"] >= 3.0),
        ("Remove clips that are not interesting enough.", lambda r: r["prune_weak"] is True),
    ]
    for prompt, check in cases:
        parsed = review.parse_refinement_instruction(prompt, cur_meta={"cap_size": 82, "length": 12.0})
        assert check(parsed), f"failed NL refinement parse for {prompt!r}: {parsed}"


def test_real_ffmpeg_nl_refinement_bgm_removal_clean_extension_and_pruning(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "DATA_DIR", tmp_path)
    monkeypatch.setattr(cli, "DATA_DIR", tmp_path)
    monkeypatch.setattr(
        "cliptorx.transcribe.scan",
        lambda *a, **kw: {
            "language": "en",
            "words": [
                {"s": 1.0, "e": 1.8, "w": "Here"},
                {"s": 1.9, "e": 2.7, "w": "is"},
                {"s": 2.8, "e": 3.8, "w": "why!"},
                {"s": 5.0, "e": 6.0, "w": "Watch"},
                {"s": 6.1, "e": 7.0, "w": "this!"},
                {"s": 16.0, "e": 16.8, "w": "Here"},
                {"s": 17.0, "e": 17.9, "w": "comes"},
                {"s": 18.0, "e": 18.9, "w": "the"},
                {"s": 19.0, "e": 19.9, "w": "second"},
                {"s": 20.0, "e": 21.0, "w": "moment"},
                {"s": 21.2, "e": 22.4, "w": "right"},
                {"s": 22.5, "e": 23.4, "w": "now!"},
            ],
            "volume": [1.0, 9.0, 9.5, 9.0] + [1.0] * 12 + [1.0, 6.0, 7.0, 6.0] + [1.0] * 8,
            "blocks": [],
        },
    )
    monkeypatch.setattr(
        "cliptorx.transcribe.transcribe",
        lambda *a, **kw: (
            [
                {"s": 0.5, "e": 1.4, "w": "Here"},
                {"s": 1.5, "e": 2.3, "w": "is"},
                {"s": 2.4, "e": 3.4, "w": "why!"},
            ],
            "en",
        ),
    )

    vid = tmp_path / "talk_src.mp4"
    bgm = tmp_path / "bg_music.m4a"
    _make_sample_video_and_bgm(vid, bgm, dur=28.0)

    out_dir = tmp_path / "proj"
    capsys.readouterr()
    rc = cli.main([
        "clip", str(vid),
        "--mode", "gaming", "--style", "viral_gaming", "--punch-zoom",
        "--bgm", str(bgm), "--clips", "2", "--min", "6", "--max", "11",
        "--min-score", "20", "--quality-mode", "quantity_first",
        "--brain", "heuristic", "--out", str(out_dir), "--json",
    ])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)["results"][0]
    pdir = Path(res["outdir"])
    clips = res["clips"]
    assert len(clips) == 2
    first_id = clips[0]["id"]
    orig_sec = float(clips[0]["seconds"])

    # 1. Remove unnecessary zoom effects + make captions smaller + remove BGM + clean version + add handles + bottom-left watermark
    rc2 = cli.main([
        "rerender", str(pdir), first_id,
        "--prompt",
        "Make the captions smaller, remove unnecessary zoom effects, remove the background music, "
        "change the watermark position to bottom-left, add my Instagram @alex_ig and YouTube @AlexYT handles, "
        "and generate a clean version without captions.",
        "--fast", "--json",
    ])
    assert rc2 == 0
    ref1 = json.loads(capsys.readouterr().out)["refined"]
    assert ref1["ok"] is True

    cap_meta = json.loads((pdir / ".studio" / first_id / "captions.json").read_text(encoding="utf-8"))["meta"]
    assert cap_meta["cap_size"] < 82
    assert cap_meta["punch_zoom"] is False
    assert cap_meta["max_zooms"] == 0
    assert cap_meta["bgm"] is None
    assert cap_meta["watermark_pos"] == "bottom-left"
    assert cap_meta["social_handles"] == {"instagram": "@alex_ig", "youtube": "@AlexYT"}

    pub_sub = pdir / "publish" / review._pub_folder_name(clips[0])
    assert (pub_sub / "clean.mp4").is_file(), "clean.mp4 must be published when added during refinement"
    assert (pub_sub / "final.mp4").is_file()
    rev_json = pdir / "review" / first_id / "review.json"
    assert rev_json.is_file()
    assert rev_json.stat().st_mtime >= (pdir / clips[0]["file"]).stat().st_mtime - 0.1

    # 1b. Combining --prompt with explicit --extend merges both cleanly
    rc2b = cli.main([
        "rerender", str(pdir), first_id,
        "--prompt", "Make captions smaller",
        "--extend", "2.0",
        "--fast", "--json",
    ])
    assert rc2b == 0
    _ = json.loads(capsys.readouterr().out)
    ext_cli_dur = float(probe(pdir / clips[0]["file"])["duration"])
    assert ext_cli_dur > orig_sec + 1.5, f"expected combined --prompt + --extend > {orig_sec + 1.5}s, got {ext_cli_dur}s"

    # 2. Extend clip genuinely longer using preserved lookahead headroom via MCP tool
    srv = mcp_server.build_mcp_server(allowed_roots=[tmp_path], data_dir=tmp_path)
    edit_tool = srv._tool_manager.get_tool("edit_and_rerender_clip").fn
    ext_res = edit_tool(
        project_dir=str(pdir),
        clip_id=first_id,
        prompt="Extend the clip to preserve the complete explanation.",
        fast=True,
    )
    assert ext_res["ok"] is True
    extended_dur = float(probe(pdir / clips[0]["file"])["duration"])
    assert extended_dur > orig_sec + 1.5, f"expected extended clip > {orig_sec + 1.5}s, got {extended_dur}s"

    # 3. Remove clips that are not interesting enough -> drops weakest clip across clips.json & publish/
    rc3 = cli.main([
        "review", str(pdir),
        "--prompt", "Remove clips that are not interesting enough.",
        "--json",
    ])
    assert rc3 == 0
    rev_out = json.loads(capsys.readouterr().out)
    pruned = rev_out["refined"]["pruned"]
    assert len(pruned["removed"]) == 1
    assert len(pruned["kept"]) == 1
    assert len([d for d in (pdir / "publish").iterdir() if d.is_dir()]) == 1
    assert len(json.loads((pdir / "clips.json").read_text(encoding="utf-8"))["clips"]) == 1
