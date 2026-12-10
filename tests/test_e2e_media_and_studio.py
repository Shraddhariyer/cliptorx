"""End-to-end integration tests: local video slicing, jump cuts, framing, punch zoom, re-render, and Web Studio."""

import json
import subprocess
from pathlib import Path

from fastapi.routing import APIRoute

from cliptorx import cli, config, frame, media, produce, subs
from cliptorx.common import probe, write_json
from cliptorx.web.app import CaptionsUpdate, RerenderRequest, create_app


def _make_synthetic_video(dest: Path, duration: float = 6.0) -> Path:
    """Create a 1280x720 synthetic MP4 with audio using FFmpeg."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", f"testsrc=size=1280x720:rate=30:duration={duration}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={duration}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", str(dest),
        ],
        check=True,
    )
    return dest


def _route_endpoint(app, path: str, method: str = "GET"):
    for r in app.routes:
        if isinstance(r, APIRoute) and r.path == path and method in r.methods:
            return r
    raise AssertionError(f"Route {method} {path} not found")


def test_frame_filtergraphs_and_punch_zoom(tmp_path):
    cfg = config.load(data_dir=tmp_path)
    info = {"width": 1920, "height": 1080, "fps": 30.0, "duration": 10.0}

    blur = frame.blur_graph(cfg, info)
    assert "[framed]" in blur and "boxblur" in blur

    stack, seam = frame.stack_graph(cfg, info, (1400, 20, 480, 360))
    assert "[framed]" in stack and seam == 768

    t1 = {"box": (100, 100, 180, 180), "items": [(0, 100, 100, 180, 180)], "mouth_series": [0.1, 2.5, 0.2]}
    t2 = {"box": (800, 100, 180, 180), "items": [(0, 800, 100, 180, 180)], "mouth_series": [2.0, 0.1, 3.0]}
    duo, duo_seam = frame.duo_graph(cfg, info, t1, t2, 1.5)
    assert "[framed]" in duo and duo_seam == 960

    crop = frame.crop_graph(cfg, info, [t1, t2], 3, 1.5)
    assert "[framed]" in crop and "crop=" in crop

    pz = frame.punch_zoom_filter("framed", "zoomed", [1.0, 5.0], 1080, 1920)
    assert pz is not None and "eval=frame" in pz and "[zoomed]" in pz


def test_local_media_metadata_slice_rerender_and_studio_routes(tmp_path):
    raw_vid = _make_synthetic_video(tmp_path / "gameplay_session.mp4", duration=5.5)
    work = tmp_path / "work"
    work.mkdir()
    meta = media.metadata(str(raw_vid), [], work)
    assert meta["is_local"] is True
    assert meta["duration"] >= 5.0

    sliced = media.video_slice(str(raw_vid), [], 0.5, 4.0, work / "slice.mp4", 720, meta=meta)
    assert sliced.exists()
    s_info = probe(sliced)
    assert 3.0 <= s_info["duration"] <= 4.0

    # Prepare a simulated Studio project folder with cached src.mp4 + captions.json
    data_dir = tmp_path / "workspace"
    proj_dir = data_dir / "2026-12-08" / "valorant" / "local__session"
    clip_id = "01_clutch-round"
    studio_dir = proj_dir / ".studio" / clip_id
    studio_dir.mkdir(parents=True)
    (studio_dir / "src.mp4").write_bytes(sliced.read_bytes())

    words = [
        {"s": 0.2, "e": 0.7, "w": "Watch"},
        {"s": 0.75, "e": 1.3, "w": "this"},
        {"s": 1.35, "e": 2.0, "w": "clutch!"},
    ]
    subs.save_captions_json(
        words,
        studio_dir / "captions.json",
        meta={
            "id": clip_id,
            "file": f"{clip_id}.mp4",
            "length": 3.2,
            "language": "en",
            "title": "INSANE clutch round",
            "cap_preset": "hormozi",
            "cap_y": 0.70,
            "cap_color": "FFFFFF",
            "cap_active": "FFD400",
            "title_style": "pill",
            "layout": "blur",
            "spike_times": [1.0],
        },
    )
    write_json(
        proj_dir / "clips.json",
        {
            "source": {"name": "Local", "title": "Gameplay Session", "url": str(raw_vid)},
            "covered": [0, 5.5],
            "clips": [
                {
                    "id": clip_id,
                    "file": f"{clip_id}.mp4",
                    "type": "skill",
                    "title": "INSANE clutch round",
                    "caption": "What a round!",
                    "hashtags": ["#valorant"],
                    "score": 85,
                    "why": "Fast action",
                    "look": "blur",
                    "start": 0.5,
                    "end": 3.7,
                    "seconds": 3.2,
                }
            ],
        },
    )

    cfg = config.load({"watermark": "@TestChannel", "punch_zoom": True, "x264_preset": "ultrafast"}, data_dir=data_dir)
    res = produce.rerender_clip(proj_dir, clip_id, {"cap_preset": "pill"}, cfg)
    out_mp4 = proj_dir / res["file"]
    assert out_mp4.exists() and out_mp4.stat().st_size > 2000
    assert (proj_dir / f"{clip_id}.srt").exists()
    assert (proj_dir / "checks" / f"{clip_id}.jpg").exists()

    out_info = probe(out_mp4)
    assert (out_info["width"], out_info["height"]) == (1080, 1920)

    # Verify FastAPI Web Studio endpoints cleanly
    app = create_app(data_dir=data_dir)
    home_html = _route_endpoint(app, "/", "GET").endpoint()
    assert "Cliptorx" in home_html.body.decode("utf-8")

    health = _route_endpoint(app, "/api/health", "GET").endpoint()
    assert health["ffmpeg"] is True

    projects = _route_endpoint(app, "/api/projects", "GET").endpoint()["projects"]
    assert len(projects) == 1
    pid = projects[0]["id"]

    detail = _route_endpoint(app, "/api/projects/{project_id}", "GET").endpoint(pid)
    assert detail["clips"][0]["has_source"] is True

    # Edit caption text via route model + endpoint
    cap_route = _route_endpoint(app, "/api/clips/{project_id}/{clip_id}/captions", "PUT")
    assert len(cap_route.dependant.body_params) == 1
    upd = cap_route.endpoint(pid, clip_id, CaptionsUpdate(find_text="clutch!", replace_text="ACE!"))
    assert upd["words"][-1]["w"] == "ACE!"

    # Grab source frame for visual facecam selector
    frame_resp = _route_endpoint(app, "/api/clips/{project_id}/{clip_id}/source-frame", "GET").endpoint(pid, clip_id)
    assert Path(frame_resp.path).exists() and Path(frame_resp.path).stat().st_size > 500

    # Trigger studio re-render with updated title & cam box
    rr_route = _route_endpoint(app, "/api/clips/{project_id}/{clip_id}/rerender", "POST")
    assert len(rr_route.dependant.body_params) == 1
    rr = rr_route.endpoint(
        pid,
        clip_id,
        RerenderRequest(
            title="ACE ROUND",
            title_style="dark",
            cap_preset="mrbeast",
            layout="stack",
            cam=[0.7, 0.0, 0.3, 0.3],
        ),
    )
    assert rr["clip"]["look"] == "stack"
    clips_meta = json.loads((proj_dir / "clips.json").read_text(encoding="utf-8"))
    assert clips_meta["clips"][0]["title"] == "ACE ROUND"


def test_jump_cuts_trim_silent_gap_and_remap_words(tmp_path):
    src = tmp_path / "with_silence.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30:duration=6.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=1.0",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=16000:duration=2.5",
            "-f", "lavfi", "-i", "sine=frequency=520:sample_rate=16000:duration=2.5",
            "-filter_complex", "[1:a][2:a][3:a]concat=n=3:v=0:a=1[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", str(src),
        ],
        check=True,
    )
    cfg = config.load({"jump_cuts": True, "silence_min_sec": 0.8}, data_dir=tmp_path)
    words = [
        {"s": 0.1, "e": 0.8, "w": "Intro"},
        {"s": 3.7, "e": 4.4, "w": "Payoff!"},
    ]
    out_jc, off, new_len, remapped = produce._apply_jump_cuts(
        src, tmp_path / "jc.mp4", 0.0, 6.0, words, cfg
    )
    assert out_jc.exists()
    assert off == 0.0
    assert new_len < 4.5
    assert len(remapped) == 2
    assert remapped[1]["s"] < 2.0


def test_cli_parser_supports_new_commands_and_flags():
    p = cli.parser()
    opts = p.parse_args([
        "clip", "video.mp4", "--topic", "Valorant", "--preset", "pill",
        "--aspect", "4:5", "--language", "hinglish", "--brain", "heuristic",
        "--punch-zoom", "--jump-cuts", "--watermark", "@me",
    ])
    assert opts.command == "clip"
    assert opts.cap_preset == "pill"
    assert opts.aspect == "4:5"
    assert opts.language == "hinglish"
    assert opts.brain == "heuristic"
    assert opts.punch_zoom is True
    assert opts.jump_cuts is True
    assert opts.watermark == "@me"

    st = p.parse_args(["studio", "--port", "9000"])
    assert st.command == "studio" and st.port == 9000
