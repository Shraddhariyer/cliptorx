"""Command-line interface: find / clip / studio / rerender / doctor / setup."""

from __future__ import annotations

import argparse
import shutil
import sys
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import brains, config, discover, pipeline, produce, setup_env
from .common import DATA_DIR, Problem, keywords_for, model_path, need, say

AGENT_EXIT = 3


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--topic", help='what the clips are about, e.g. "GTA 6", "Valorant", "podcast"')
    p.add_argument("--keywords", help="comma-separated title keywords (default: derived from --topic)")
    p.add_argument(
        "--cookies",
        choices=["chrome", "edge", "firefox", "brave", "safari", "opera", "vivaldi"],
        help="use this browser's cookies (age-restricted YouTube, Kick, sub-only VODs)",
    )


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="myclip",
        description="Turn livestreams & local videos into captioned vertical clips + launch Web Studio.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    f = sub.add_parser("find", help="list top recent streams for a topic")
    _common(f)
    f.add_argument("--count", type=int, default=8)
    f.add_argument("--when", choices=["hour", "today", "week", "month"])
    f.add_argument("--search", help="exact YouTube search words (default: '<topic> stream')")

    c = sub.add_parser("clip", help="make clips from stream URLs or local video files")
    _common(c)
    c.add_argument("urls", nargs="*", help="stream URLs (YouTube/Twitch/Kick) or local video file paths")
    c.add_argument("--find", action="store_true", help="find streams for --topic and clip them")
    c.add_argument("--count", type=int, default=5, help="with --find: how many streams")
    c.add_argument("--when", choices=["hour", "today", "week", "month"])
    c.add_argument("--search", help="with --find: exact YouTube search words")
    c.add_argument("--out", help="custom output directory (default: ~/MyClip)")
    c.add_argument("--clips", type=int, help="clips per stream/video (default 3)")
    c.add_argument("--focus", help='extra guidance for moment picking, e.g. "clutch plays"')
    c.add_argument(
        "--brain",
        default="auto",
        choices=["auto", "claude", "codex", "gemini", "opencode", "ollama", "openai", "agent", "heuristic"],
        help="moment-picking backend",
    )
    c.add_argument("--model", help="model name for the brain backend")
    c.add_argument("--section", help='only clip a slice, e.g. "1:00:00-2:30:00"')
    c.add_argument("--new-only", action="store_true", help="only the part after the previous run")
    c.add_argument("--layout", choices=list(config.LAYOUT_MODES))
    c.add_argument("--aspect", choices=list(config.ASPECT_DIMENSIONS), help="output aspect ratio")
    c.add_argument("--cam", help="facecam box as fractions x,y,w,h (e.g. 0.72,0.0,0.28,0.3)")
    c.add_argument("--preset", dest="cap_preset", choices=list(config.CAPTION_PRESETS), help="caption preset")
    c.add_argument("--title-style", choices=list(config.TITLE_STYLES), help="title bar style")
    c.add_argument("--language", help='speech language ("auto", "hinglish", "en", "hi", ...)')
    c.add_argument("--scan-model", help="Whisper model for scanning (tiny/base/small/...)")
    c.add_argument("--caption-model", help="Whisper model for clip captions (base/small/medium/large-v3-turbo)")
    c.add_argument("--min", dest="min_len", type=int, help="minimum clip length (seconds)")
    c.add_argument("--max", dest="max_len", type=int, help="maximum clip length (seconds)")
    c.add_argument("--parallel", type=int, default=2, help="streams processed concurrently")
    c.add_argument("--fast", action="store_true", help="use hardware H.264 encoder when available")
    c.add_argument("--punch-zoom", action="store_true", default=None, help="add subtle zoom burst on spikes")
    c.add_argument("--jump-cuts", action="store_true", default=None, help="trim long silent pauses")
    c.add_argument("--watermark", help='overlay channel handle watermark, e.g. "@MyChannel"')
    c.add_argument("--bgm", help="path to optional background music audio file")
    c.add_argument("--vtt", dest="export_vtt", action="store_true", default=None, help="also export .vtt subtitles")
    c.add_argument("--repick", action="store_true", help="re-pick moments (keeps cached downloads)")
    c.add_argument("--keep-audio", action="store_true", help="keep full stream audio afterwards")

    st = sub.add_parser("studio", help="launch the local Web Studio dashboard & clip editor")
    st.add_argument("--host", default="127.0.0.1")
    st.add_argument("--port", type=int, default=8765)
    st.add_argument("--open", action="store_true", help="open browser automatically")

    rr = sub.add_parser("rerender", help="re-render a clip from cached Studio state")
    rr.add_argument("folder", help="clip output directory containing .studio/")
    rr.add_argument("clip_id", help="clip stem ID (e.g. 01_mythpat-insane-moment)")
    rr.add_argument("--preset", dest="cap_preset", choices=list(config.CAPTION_PRESETS))
    rr.add_argument("--title", help="new title bar text")
    rr.add_argument("--layout", choices=list(config.LAYOUT_MODES))
    rr.add_argument("--cam", help="facecam box x,y,w,h")
    rr.add_argument("--fast", action="store_true")

    sub.add_parser("doctor", help="check installed tools, GPU, models, and backends")
    su = sub.add_parser("setup", help="install dependencies and download speech/face models")
    su.add_argument("--current-env", action="store_true", help="install into current Python environment")
    return p


def doctor() -> int:
    ok = True
    for tool in ("ffmpeg", "ffprobe", "yt-dlp"):
        found = shutil.which(tool)
        print(f"  {'ok ' if found else 'MISSING'} {tool}")
        ok &= bool(found)
    js = shutil.which("deno") or shutil.which("node") or shutil.which("bun")
    print(f"  {'ok ' if js else 'MISSING'} JavaScript runtime (deno/node/bun)")
    for mod in ("faster_whisper", "cv2", "PIL", "fastapi", "uvicorn"):
        try:
            __import__(mod)
            print(f"  ok  python:{mod}")
        except ImportError:
            print(f"  -   python:{mod} (optional or not in active env)")
    try:
        import ctranslate2
        cuda_n = ctranslate2.get_cuda_device_count()
        print(f"  {'ok ' if cuda_n else ' - '} CUDA GPU devices: {cuda_n}")
    except Exception:
        print("   -  CUDA check unavailable (CPU mode)")
    for b in brains.CLI_ORDER:
        print(f"  {'ok ' if shutil.which(b) else ' - '} {b} CLI")
    print(f"  {'ok ' if brains.ollama_available() else ' - '} Ollama local server")
    print(f"  brain chosen with --brain auto: {brains.choose('auto')}")
    face = model_path("face_yunet.onnx")
    print(f"  {'ok ' if face.exists() else ' - '} face model ({face})")
    print(f"  output folder: {DATA_DIR}")
    return 0 if ok else 1


def print_found(found: list[dict]) -> None:
    print()
    for i, s in enumerate(found, 1):
        live = " LIVE" if s["live"] else ""
        views = f"{s['views']:,}" if s["views"] else "?"
        length = f"{s['seconds'] // 3600}h{s['seconds'] // 60 % 60:02d}m" if s["seconds"] else ""
        print(f"  {i}. {s['name'][:24]:24} {views:>11} views {length:>6}{live}  {s['title'][:60]}")
        print(f"     {s['url']}   ({s['from']})")
    print()


def main(argv: list[str] | None = None) -> int:
    opts = parser().parse_args(argv)
    try:
        if opts.command == "doctor":
            return doctor()
        if opts.command == "setup":
            return setup_env.main(["--current-env"] if opts.current_env else [])
        if opts.command == "studio":
            from .web.app import run_studio
            if opts.open:
                webbrowser.open(f"http://{opts.host}:{opts.port}")
            run_studio(host=opts.host, port=opts.port)
            return 0
        if opts.command == "rerender":
            cfg = config.load()
            overrides: dict = {"fast": opts.fast}
            if opts.cap_preset:
                overrides["cap_preset"] = opts.cap_preset
            if opts.title is not None:
                overrides["title"] = opts.title
            if opts.layout:
                overrides["layout"] = opts.layout
            if opts.cam:
                overrides["cam"] = [float(v) for v in opts.cam.split(",")]
            res = produce.rerender_clip(Path(opts.folder), opts.clip_id, overrides, cfg)
            say(f"re-rendered {res['file']} ({res['look']})", "good")
            return 0

        need("ffmpeg", "Install ffmpeg (macOS: brew install ffmpeg, Windows: winget install Gyan.FFmpeg).")
        cfg = config.load({
            "search_when": getattr(opts, "when", None),
            "clips": getattr(opts, "clips", None),
            "layout": getattr(opts, "layout", None),
            "aspect": getattr(opts, "aspect", None),
            "cap_preset": getattr(opts, "cap_preset", None),
            "title_style": getattr(opts, "title_style", None),
            "scan_model": getattr(opts, "scan_model", None),
            "caption_model": getattr(opts, "caption_model", None),
            "min_len": getattr(opts, "min_len", None),
            "max_len": getattr(opts, "max_len", None),
            "language": getattr(opts, "language", None),
            "punch_zoom": getattr(opts, "punch_zoom", None),
            "jump_cuts": getattr(opts, "jump_cuts", None),
            "watermark": getattr(opts, "watermark", None),
            "bgm": getattr(opts, "bgm", None),
            "export_vtt": getattr(opts, "export_vtt", None),
        })
        words = keywords_for(opts.topic, opts.keywords)

        if opts.command == "find":
            need("yt-dlp", "Run `myclip setup` first.")
            if not opts.topic and not opts.search:
                raise Problem("provide --topic (or --search words)")
            found = discover.find(opts.topic, words, cfg, opts.count, opts.search, opts.cookies)
            if not found:
                raise Problem(
                    f"nothing found. Try --when week, other --keywords, or add creators to {DATA_DIR / 'watchlist.txt'}"
                )
            print_found(found)
            return 0

        urls = list(opts.urls)
        if opts.find:
            need("yt-dlp", "Run `myclip setup` first.")
            if not opts.topic:
                raise Problem("--find requires --topic")
            found = discover.find(opts.topic, words, cfg, opts.count, opts.search, opts.cookies)
            print_found(found)
            urls += [s["url"] for s in found]
        if not urls:
            raise Problem("provide stream URL(s), local video path(s), or --find --topic \"...\"")

        opts.cam_box = None
        if opts.cam:
            try:
                opts.cam_box = tuple(float(v) for v in opts.cam.split(","))
                assert len(opts.cam_box) == 4
            except (ValueError, AssertionError):
                raise Problem("--cam requires four comma-separated numbers: x,y,w,h") from None

        opts.brain_resolved = brains.choose(opts.brain)
        say(f"moments picked by: {opts.brain_resolved} | captions: {cfg['cap_preset']} | lang: {cfg['language']}", "info")

        results, waiting, failed = [], [], []

        def one(src: str):
            try:
                try:
                    return pipeline.process(src, opts, cfg)
                except brains.SignedOut as exc:
                    if opts.brain != "auto":
                        raise
                    say(f"{exc} Switching to heuristic picker.", "warn")
                    opts.brain_resolved = "heuristic"
                    return pipeline.process(src, opts, cfg)
            except brains.NeedAgent as need_more:
                waiting.extend(need_more.waiting)
            except Exception as exc:  # noqa: BLE001
                failed.append((src, str(exc)))
                say(f"{src}: {str(exc)[:400]}", "bad")
            return None

        with ThreadPoolExecutor(max_workers=max(1, opts.parallel)) as pool:
            results = [r for r in pool.map(one, urls) if r]

        print()
        total = sum(len(r["clips"]) for r in results)
        if results:
            say(f"done: {total} clip(s) from {len(results)} source(s)", "good")
        for r in results:
            print(f"\n  {r['name']}: {r['title'][:64]}\n  {r['summary']}\n  folder: {r['outdir']}")
            for c in r["clips"]:
                print(f"    [{c['score']}] {c['seconds']:>3.0f}s  {c['file']}  {c['title'] or ''}")
        if waiting:
            print("\nAGENT MODE: answer these transcript parts, then re-run the same command:\n")
            for q, a in waiting:
                print(f"  {q}\n    -> {a}")
            return AGENT_EXIT
        if failed and not results:
            return 1
        return 0
    except Problem as exc:
        say(str(exc), "bad")
        return 1
    except KeyboardInterrupt:
        print("\nstopped. Run the same command again to resume.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
