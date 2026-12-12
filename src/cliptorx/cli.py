"""Command-line interface: find / clip / analyze / run / render / validate / studio / rerender / brand / doctor / setup."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from . import (
    __tagline__,
    __version__,
    brains,
    branding,
    common,
    config,
    creator,
    discover,
    hardware,
    highlights,
    live,
    media,
    migration,
    pipeline,
    produce,
    qa,
    review,
    schema,
    setup_env,
    skills,
    store,
    transcribe,
)
from .common import (
    DATA_DIR,
    Problem,
    emit_event,
    keywords_for,
    model_path,
    need,
    probe,
    read_json,
    say,
    set_output_mode,
    write_json,
)

AGENT_EXIT = 3
_INITIAL_DATA_DIR = DATA_DIR


def _data_dir() -> Path:
    return DATA_DIR if DATA_DIR != _INITIAL_DATA_DIR else common.DATA_DIR


def _output_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--json", dest="json_out", action="store_true", help="emit machine-readable JSON result")
    p.add_argument("--jsonl-events", action="store_true", help="stream structured JSONL progress events")


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--topic", help='what the clips are about, e.g. "GTA 6", "Valorant", "podcast"')
    p.add_argument("--keywords", help="comma-separated title keywords (default: derived from --topic)")
    p.add_argument(
        "--cookies",
        choices=["chrome", "edge", "firefox", "brave", "safari", "opera", "vivaldi"],
        help="use this browser's cookies (age-restricted YouTube, Kick, sub-only VODs)",
    )
    _output_flags(p)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cliptorx",
        description=f"Cliptorx v{__version__} — {__tagline__} Open-source local-first AI video clipping & editing engine.",
    )
    p.add_argument("-V", "--version", action="version", version=f"cliptorx {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    f = sub.add_parser("find", help="list top recent streams for a topic")
    _common(f)
    f.add_argument("--count", type=int, default=8)
    f.add_argument("--when", choices=["hour", "today", "week", "month"])
    f.add_argument("--search", help="exact YouTube search words (default: '<topic> stream')")

    an = sub.add_parser("analyze", help="extract metadata, transcript, and candidate highlights without rendering")
    _common(an)
    an.add_argument("source", help="stream URL or local video/audio file")
    an.add_argument("--mode", choices=list(schema.CONTENT_MODES), default="auto")
    an.add_argument("--language", help='speech language ("auto", "hinglish", "en", "hi", ...)')
    an.add_argument("--scan-model", help="Whisper model for scanning")
    an.add_argument("--clips", type=int, default=3)
    an.add_argument("--brain", default="auto")
    an.add_argument("--model", help="model name for AI brain")
    an.add_argument("--section", help='only analyze a slice, e.g. "0:00:00-0:30:00"')
    an.add_argument("--captions", help="optional external captions file (.json3/.vtt/.srt/.json) for discovery")
    an.add_argument("--tx-strategy", dest="tx_strategy", choices=list(config.TX_STRATEGIES), default="auto", help="discovery transcription strategy")
    an.add_argument("--out", help="optional JSON output file path")

    c = sub.add_parser("clip", help="make clips from stream URLs, local video files, or a natural-language prompt")
    _common(c)
    c.add_argument("urls", nargs="*", help="stream URLs (YouTube/Twitch/Kick) or local video file paths")
    c.add_argument("--find", action="store_true", help="find streams for --topic and clip them")
    c.add_argument("--count", type=int, default=5, help="with --find: how many streams")
    c.add_argument("--when", choices=["hour", "today", "week", "month"])
    c.add_argument("--search", help="with --find: exact YouTube search words")
    c.add_argument("--out", help="custom output directory (default: ~/Cliptorx)")
    c.add_argument("--prompt", help="natural-language editing instruction compiled into JobSpec")
    c.add_argument("--mode", choices=list(schema.CONTENT_MODES), help="content clipping profile")
    c.add_argument("--save-job", help="write resolved JobSpec YAML/JSON to this path")
    c.add_argument("--dry-run", action="store_true", help="validate and output JobSpec without rendering")
    c.add_argument("--clips", type=int, help="clips per stream/video (default 3)")
    c.add_argument("--focus", help='extra guidance for moment picking, e.g. "clutch plays"')
    c.add_argument(
        "--brain",
        default=None,
        choices=["auto", "claude", "codex", "gemini", "opencode", "ollama", "openai", "agent", "heuristic"],
        help="moment-picking backend",
    )
    c.add_argument("--model", help="model name for the brain backend")
    c.add_argument("--section", help='only clip a slice, e.g. "1:00:00-2:30:00"')
    c.add_argument("--new-only", action="store_true", help="only the part after the previous run")
    c.add_argument("--layout", choices=list(config.LAYOUT_MODES))
    c.add_argument("--game-preset", dest="game_preset", choices=list(config.GAME_PRESETS), help="gaming HUD preservation preset")
    c.add_argument("--watermark-mode", dest="watermark_mode", choices=list(config.WATERMARK_MODES), help="watermark entrance/timing animation")
    c.add_argument("--aspect", choices=list(config.ASPECT_DIMENSIONS), help="output aspect ratio")
    c.add_argument("--cam", help="facecam box as fractions x,y,w,h (e.g. 0.72,0.0,0.28,0.3)")
    c.add_argument("--preset", dest="cap_preset", choices=list(config.CAPTION_PRESETS), help="caption preset")
    c.add_argument("--style", "--editing-style", dest="editing_style", choices=[
        "custom", "viral_gaming", "clean_gaming", "cinematic", "podcast",
        "educational", "storytelling", "funny_moments", "minimal", "high_energy",
    ], help="coherent editing style profile")
    c.add_argument("--lower-third", action="store_true", default=None, help="show brief opening lower-third overlay")
    c.add_argument("--title-style", choices=list(config.TITLE_STYLES), help="title bar style")
    c.add_argument("--language", help='speech language ("auto", "hinglish", "en", "hi", "mr", "ta", "te", "bn", ...)')
    c.add_argument("--audio-track", type=int, default=None, help="audio stream index for multi-track OBS recordings")
    c.add_argument("--diarize", action="store_true", default=None, help="detect and label multiple speakers")
    c.add_argument("--dual-subs", dest="dual_language", action="store_true", default=None, help="show primary + English translation subtitles")
    c.add_argument("--speaker-colors", action="store_true", default=None, help="color captions per detected speaker")
    c.add_argument("--scan-model", help="Whisper model for scanning (tiny/base/small/...)")
    c.add_argument("--caption-model", help="Whisper model for clip captions (base/small/medium/large-v3-turbo)")
    c.add_argument("--tx-strategy", dest="tx_strategy", choices=list(config.TX_STRATEGIES), help="transcription strategy (auto/captions_assist/audio)")
    c.add_argument("--captions", help="optional external captions file (.json3/.vtt/.srt/.json) for discovery")
    c.add_argument("--highlights", help="supplied highlight picks JSON file, inline JSON, or 'start-end:Title,...'")
    c.add_argument("--snap-highlights", action="store_true", help="snap supplied --highlights timestamps to nearest spoken words")
    c.add_argument("--min", dest="min_len", type=int, help="minimum clip length (seconds)")
    c.add_argument("--max", dest="max_len", type=int, help="maximum clip length (seconds)")
    c.add_argument("--min-score", dest="min_score", type=int, help="minimum editorial highlight score (1-99)")
    c.add_argument("--quality-mode", choices=["quality_first", "quantity_first"], help="quality_first omits weak clips; quantity_first fills requested count")
    c.add_argument("--parallel", type=int, default=2, help="streams processed concurrently")
    c.add_argument("--fast", action="store_true", help="use hardware H.264 encoder when available")
    c.add_argument("--punch-zoom", action="store_true", default=None, help="add subtle zoom burst on spikes")
    c.add_argument("--jump-cuts", action="store_true", default=None, help="trim long silent pauses")
    c.add_argument("--color", dest="color_preset", choices=["none", "vibrant", "cinematic", "clean"], help="color grade preset")
    c.add_argument("--fade", dest="fade_io", action="store_true", default=None, help="subtle video/audio fade in/out")
    c.add_argument("--progress-bar", action="store_true", default=None, help="animated progress bar along bottom edge")
    c.add_argument("--speed", dest="speed_factor", type=float, default=None, help="playback speed multiplier (e.g. 1.1)")
    c.add_argument("--profile", help="apply saved creator onboarding profile slug")
    c.add_argument("--brand-kit", help="apply saved creator brand kit by name")
    c.add_argument("--watermark", help='overlay channel handle watermark, e.g. "@MyChannel"')
    c.add_argument("--logo", dest="logo_path", help="path to creator PNG/JPG logo badge")
    c.add_argument("--intro", dest="intro_path", help="optional intro video stitched before each clip")
    c.add_argument("--outro", dest="outro_path", help="optional outro video stitched after each clip")
    c.add_argument("--cta", dest="cta_text", help='end-card CTA pill banner e.g. "Follow for more"')
    c.add_argument("--bgm", help="path to optional background music audio file")
    c.add_argument("--denoise", dest="audio_denoise", action="store_true", default=None, help="apply light audio noise reduction")
    c.add_argument("--compress", dest="audio_compress", action="store_true", default=None, help="apply vocal compression leveling")
    c.add_argument("--profanity-mute", action="store_true", default=None, help="mute & mask profanity words")
    c.add_argument("--clean", dest="export_clean", action="store_true", default=None, help="also export clean.mp4 without overlays")
    c.add_argument("--platforms", help="comma-separated export profiles (youtube_shorts,tiktok,instagram_reels,...)")
    c.add_argument("--vtt", dest="export_vtt", action="store_true", default=None, help="also export .vtt subtitles")
    c.add_argument("--resume", action="store_true", help="skip already-rendered clips and resume from checkpoints")
    c.add_argument("--repick", action="store_true", help="re-pick moments (keeps cached downloads)")
    c.add_argument("--keep-audio", action="store_true", help="keep full stream audio afterwards")

    rn = sub.add_parser("run", help="execute a validated YAML or JSON JobSpec file")
    rn.add_argument("job_file", help="path to job.yaml or job.json")
    rn.add_argument("--dry-run", action="store_true", help="validate JobSpec without running")
    _output_flags(rn)

    val = sub.add_parser("validate", help="validate a JobSpec YAML/JSON file or verify rendered project outputs")
    val.add_argument("target", help="path to job.yaml/job.json or rendered project directory")
    _output_flags(val)

    rnd = sub.add_parser("render", help="render or re-render clips in an existing output project directory")
    rnd.add_argument("project_dir", help="output folder containing clips.json / .studio/")
    rnd.add_argument("--clip-id", help="optional single clip ID")
    rnd.add_argument("--preset", dest="cap_preset", choices=list(config.CAPTION_PRESETS))
    rnd.add_argument("--layout", choices=list(config.LAYOUT_MODES))
    rnd.add_argument("--fast", action="store_true")
    _output_flags(rnd)

    rev = sub.add_parser("review", help="generate visual QA review bundles or apply bounded review fixes")
    rev.add_argument("project_dir", help="project output directory containing clips.json / .studio/")
    rev.add_argument("--clip-id", help="optional single clip ID to review/fix")
    rev.add_argument("--prompt", help="natural-language refinement instruction (e.g. 'Make the captions smaller')")
    rev.add_argument("--fix", help=f"comma-separated fixes: {', '.join(review.REVIEW_FIXES)}")
    rev.add_argument("--auto-fix", action="store_true", help="apply deterministic recommended fixes (bounded)")
    rev.add_argument("--max-attempts", type=int, default=2, help="maximum bounded auto-fix attempts per clip")
    _output_flags(rev)

    st = sub.add_parser("studio", help="launch the local Web Studio dashboard & clip editor")
    st.add_argument("--host", default="127.0.0.1")
    st.add_argument("--port", type=int, default=8765)
    st.add_argument("--open", action="store_true", help="open browser automatically")

    rr = sub.add_parser("rerender", help="re-render a clip from cached Studio state")
    rr.add_argument("folder", help="clip output directory containing .studio/")
    rr.add_argument("clip_id", help="clip stem ID (e.g. 01_mythpat-insane-moment)")
    rr.add_argument("--prompt", help="natural-language edit instruction for this clip")
    rr.add_argument("--preset", dest="cap_preset", choices=list(config.CAPTION_PRESETS))
    rr.add_argument("--cap-size", dest="cap_size", type=int, help="caption font size (e.g. 64)")
    rr.add_argument("--style", dest="editing_style", choices=[
        "custom", "viral_gaming", "clean_gaming", "cinematic", "podcast",
        "educational", "storytelling", "funny_moments", "minimal", "high_energy",
    ])
    rr.add_argument("--no-zoom", dest="no_zoom", action="store_true", help="disable punch zoom bursts")
    rr.add_argument("--no-bgm", dest="no_bgm", action="store_true", help="remove background music track")
    rr.add_argument("--clean", dest="export_clean", action="store_true", help="also generate clean.mp4 without captions")
    rr.add_argument("--watermark", help="watermark text")
    rr.add_argument("--watermark-pos", dest="watermark_pos", choices=list(config.WATERMARK_POSITIONS))
    rr.add_argument("--extend", dest="extend_sec", type=float, help="extend clip ending by N seconds (if headroom exists)")
    rr.add_argument("--title", help="new title bar text")
    rr.add_argument("--layout", choices=list(config.LAYOUT_MODES))
    rr.add_argument("--cam", help="facecam box x,y,w,h")
    rr.add_argument("--fast", action="store_true")
    _output_flags(rr)

    br = sub.add_parser("brand", help="manage reusable creator brand kits")
    br_sub = br.add_subparsers(dest="brand_action", required=True)
    br_list = br_sub.add_parser("list", help="list saved brand kits")
    _output_flags(br_list)
    br_create = br_sub.add_parser("create", help="create or update a brand kit")
    br_create.add_argument("name", help="brand kit name (slug)")
    br_create.add_argument("--creator", help="creator display name")
    br_create.add_argument("--youtube", help="YouTube handle e.g. @mychannel")
    br_create.add_argument("--instagram", help="Instagram handle")
    br_create.add_argument("--tiktok", help="TikTok handle")
    br_create.add_argument("--twitch", help="Twitch handle")
    br_create.add_argument("--kick", help="Kick handle")
    br_create.add_argument("--logo", help="path to creator logo PNG/JPG")
    br_create.add_argument("--intro", help="path to creator intro clip")
    br_create.add_argument("--outro", help="path to creator outro clip")
    br_create.add_argument("--cta", help='default CTA banner text e.g. "Follow for more"')
    br_create.add_argument("--position", default="top_right", choices=["top_left", "top_right", "bottom_left", "bottom_right"])
    br_create.add_argument("--opacity", type=float, default=0.75)
    _output_flags(br_create)
    br_show = br_sub.add_parser("show", help="show a saved brand kit")
    br_show.add_argument("name")
    _output_flags(br_show)

    def _profile_flags(pr_p: argparse.ArgumentParser) -> None:
        pr_p.add_argument("--name", dest="creator_name", help="creator display name")
        pr_p.add_argument("--slug", help="profile slug name (default derived from creator name)")
        pr_p.add_argument("--youtube", help="YouTube handle e.g. @mychannel")
        pr_p.add_argument("--instagram", help="Instagram handle")
        pr_p.add_argument("--tiktok", help="TikTok handle")
        pr_p.add_argument("--twitch", help="Twitch handle")
        pr_p.add_argument("--kick", help="Kick handle")
        pr_p.add_argument("--logo", help="path to creator logo PNG/JPG")
        pr_p.add_argument("--mode", choices=list(schema.CONTENT_MODES), default="auto")
        pr_p.add_argument("--language", default="auto", help="preferred caption language")
        pr_p.add_argument("--style", dest="editing_style", choices=[
            "custom", "viral_gaming", "clean_gaming", "cinematic", "podcast",
            "educational", "storytelling", "funny_moments", "minimal", "high_energy",
        ], default="custom")
        pr_p.add_argument("--preset", dest="cap_preset", choices=list(config.CAPTION_PRESETS), default="pill")
        pr_p.add_argument("--min", dest="min_len", type=int, default=20)
        pr_p.add_argument("--max", dest="max_len", type=int, default=59)
        pr_p.add_argument("--platforms", default="youtube_shorts", help="comma-separated default export platforms")
        pr_p.add_argument("--aspect", default="9:16", choices=list(config.ASPECT_DIMENSIONS), help="default aspect ratio")
        pr_p.add_argument("--bgm", default=None, help="optional default background music audio path")
        pr_p.add_argument("--bgm-db", dest="bgm_db", type=float, default=-24.0, help="default background music gain (dB)")
        pr_p.add_argument("--min-score", dest="min_score", type=int, default=40, help="minimum highlight quality score (1-99)")
        pr_p.add_argument("--position", default="top-right", choices=["top-left", "top-right", "bottom-left", "bottom-right"])
        pr_p.add_argument("--opacity", type=float, default=0.75)
        pr_p.add_argument("--cta", help="optional default CTA text")
        pr_p.add_argument("--set-default", action="store_true", help="set as default profile in settings.json")

    ob = sub.add_parser("onboard", help="run creator onboarding and save reusable preferences")
    _profile_flags(ob)
    ob.add_argument("--non-interactive", action="store_true", help="skip interactive prompts for omitted values")
    _output_flags(ob)

    pr = sub.add_parser("profile", help="manage saved creator profiles")
    pr_sub = pr.add_subparsers(dest="profile_action", required=True)
    pr_list = pr_sub.add_parser("list", help="list saved creator profiles")
    _output_flags(pr_list)
    pr_create = pr_sub.add_parser("create", help="create or update a creator profile")
    pr_create.add_argument("profile_slug", help="profile slug identifier")
    _profile_flags(pr_create)
    _output_flags(pr_create)
    pr_use = pr_sub.add_parser("use", help="switch active creator profile")
    pr_use.add_argument("profile_slug")
    _output_flags(pr_use)
    pr_show = pr_sub.add_parser("show", help="show active or named creator profile")
    pr_show.add_argument("profile_slug", nargs="?")
    _output_flags(pr_show)
    pr_miss = pr_sub.add_parser("missing", help="check missing creator onboarding preferences")
    pr_miss.add_argument("profile_slug", nargs="?")
    _output_flags(pr_miss)

    rsm = sub.add_parser("resume", help="resume a previously saved or interrupted job by job ID")
    rsm.add_argument("job_id", help="job ID from `cliptorx status --json`")
    rsm.add_argument("--tx-strategy", dest="tx_strategy", choices=list(config.TX_STRATEGIES), help="switch transcription strategy on resume")
    rsm.add_argument("--captions", help="supply external captions (.json3/.vtt/.srt/.json) on resume")
    rsm.add_argument("--highlights", help="supply selected highlights JSON or range string on resume")
    rsm.add_argument("--brain", choices=["auto", "claude", "codex", "gemini", "opencode", "ollama", "openai", "agent", "heuristic"], default="auto")
    _output_flags(rsm)

    cnl = sub.add_parser("cancel", help="request cancellation for a queued/running job")
    cnl.add_argument("job_id", help="job ID to cancel")
    _output_flags(cnl)

    stat = sub.add_parser("status", help="show recent jobs/projects in workspace")
    _output_flags(stat)

    doc = sub.add_parser("doctor", help="check installed tools, hardware, GPU/encoders, models, and backends")
    _output_flags(doc)

    mig = sub.add_parser("migrate", help="non-destructively migrate legacy myclip profiles, brand kits, settings, and job DB")
    mig.add_argument("--from", dest="from_dir", help="legacy myclip data directory (default: ~/MyClip)")
    mig.add_argument("--to", dest="to_dir", help="target Cliptorx data directory (default: ~/Cliptorx)")
    mig.add_argument("--dry-run", action="store_true", help="preview files to copy without writing")
    _output_flags(mig)

    lv = sub.add_parser("live", help="optional rolling-buffer live stream or OBS folder clipper")
    lv.add_argument("--source", help="live URL, RTMP/HLS stream, or test video feed")
    lv.add_argument("--watch-dir", help="OBS recording / replay folder to watch")
    lv.add_argument("--trigger-file", help="path to hotkey/StreamDeck trigger file (touch to clip)")
    lv.add_argument("--out", help="output folder for live clips (default: ~/Cliptorx/live)")
    lv.add_argument("--pre", type=float, default=30.0, help="seconds of rolling history to include per clip")
    lv.add_argument("--segment-sec", type=int, default=5, help="rolling buffer segment length in seconds")
    lv.add_argument("--auto-spike", action="store_true", help="auto-trigger instant clips on reaction audio spikes")
    lv.add_argument("--iterations", type=int, default=None, help="optional max poll cycles before stopping")
    _output_flags(lv)

    su = sub.add_parser("setup", help="install dependencies and optional speech/face models")
    su.add_argument("--current-env", action="store_true", help="install into current Python environment")
    su.add_argument("--profile", choices=["core", "studio", "advanced", "agent", "full"], default="core")
    su.add_argument("--download-models", action="store_true", help="pre-download Whisper base and YuNet face models")
    su.add_argument("--verify-smoke", action="store_true", help="run quick synthetic FFmpeg render test")

    sk = sub.add_parser("skill", help="install, inspect, remove, or export portable IDE agent skills")
    sk_sub = sk.add_subparsers(dest="skill_action", required=True)
    def _skill_scope_flags(p_sk: argparse.ArgumentParser) -> None:
        p_sk.add_argument(
            "--agent",
            help=f"target agent(s), comma-separated or 'all' ({', '.join(skills.SUPPORTED_AGENTS)})",
        )
        p_sk.add_argument("--scope", choices=["user", "project", "all"], default="user")
        p_sk.add_argument("--target", help="workspace directory for project-scoped installation (default cwd)")
        p_sk.add_argument("--home", help="override home directory for user-scoped installation")

    sk_stat = sk_sub.add_parser("status", help="detect installed skills, versions, and executable paths")
    _skill_scope_flags(sk_stat)
    _output_flags(sk_stat)

    sk_inst = sk_sub.add_parser("install", help="install or upgrade the portable cliptorx skill bundle")
    _skill_scope_flags(sk_inst)
    sk_inst.add_argument("--with-mcp", action="store_true", help="also configure local stdio MCP entry safely")
    sk_inst.add_argument("--force", action="store_true", help="overwrite existing unmanaged skill directory")
    sk_inst.add_argument("--dry-run", action="store_true")
    _output_flags(sk_inst)

    sk_rem = sk_sub.add_parser("remove", help="remove installed cliptorx skill and optional MCP entry")
    _skill_scope_flags(sk_rem)
    sk_rem.add_argument("--with-mcp", action="store_true", help="also remove cliptorx MCP entry from agent config")
    sk_rem.add_argument("--dry-run", action="store_true")
    _output_flags(sk_rem)

    sk_exp = sk_sub.add_parser("export-bundle", help="export standalone portable cliptorx-skill zip archive")
    sk_exp.add_argument("--out", help="destination directory for exported skill zip")
    _output_flags(sk_exp)

    mcp_p = sub.add_parser("mcp", help="run optional local cliptorx-mcp server over stdio")
    mcp_p.add_argument("--allow-dir", action="append", default=[], help="extra authorized workspace root directory")
    mcp_p.add_argument("--data-dir", help="override CLIPTORX_HOME data/output directory")
    return p


def doctor_report() -> dict:
    tools = {t: bool(shutil.which(t)) for t in ("ffmpeg", "ffprobe", "yt-dlp")}
    js = bool(shutil.which("deno") or shutil.which("node") or shutil.which("bun"))
    py_mods = {}
    for mod in ("faster_whisper", "cv2", "PIL", "fastapi", "uvicorn", "pydantic", "yaml", "mcp"):
        try:
            __import__(mod)
            py_mods[mod] = True
        except ImportError:
            py_mods[mod] = False
    hw = hardware.detect_hardware(data_dir=DATA_DIR, check_encoders=tools["ffmpeg"])
    cli_brains = {b: bool(shutil.which(b)) for b in brains.CLI_ORDER}
    ollama_ok = brains.ollama_available()
    face = model_path("face_yunet.onnx")
    whisper_dir = model_path("whisper")
    cached_models: list[str] = []
    try:
        if whisper_dir.exists():
            cached_models = sorted({p.name.replace("models--Systran--faster-whisper-", "") for p in whisper_dir.iterdir() if p.is_dir()})
    except OSError:
        pass
    ok = tools["ffmpeg"] and tools["ffprobe"] and py_mods["cv2"] and py_mods["PIL"]
    return {
        "ok": ok,
        "app": "Cliptorx",
        "version": __version__,
        "tools": {**tools, "js_runtime": js},
        "python_modules": py_mods,
        "hardware": hw,
        "ai_backends": {
            "cli": cli_brains,
            "ollama": ollama_ok,
            "openai_env": bool(__import__("os").environ.get("OPENAI_API_KEY")),
            "auto_choice": brains.choose("auto"),
        },
        "models": {
            "face_yunet": face.exists(),
            "whisper_dir": str(whisper_dir),
            "whisper_cached": cached_models,
        },
        "output_folder": str(DATA_DIR),
    }


def doctor(json_out: bool = False) -> int:
    rep = doctor_report()
    if json_out:
        print(json.dumps(rep, indent=2))
        return 0 if rep["ok"] else 1
    for tool, found in rep["tools"].items():
        print(f"  {'ok ' if found else 'MISSING'} {tool}")
    for mod, found in rep["python_modules"].items():
        print(f"  {'ok ' if found else ' - '} python:{mod}")
    hw = rep["hardware"]
    print(f"  cpu: {hw['cpu_cores']} cores | ram: {hw['ram_total_gb']} GB | disk free: {hw['disk_free_gb']} GB")
    print(f"  cuda devices: {hw['cuda_devices']} | encoders: {', '.join(hw['encoders']) or 'none'}")
    print(f"  recommended profile: {hw['recommended']['profile']} (scan={hw['recommended']['scan_model']}, caption={hw['recommended']['caption_model']})")
    for b, found in rep["ai_backends"]["cli"].items():
        print(f"  {'ok ' if found else ' - '} {b} CLI")
    print(f"  {'ok ' if rep['ai_backends']['ollama'] else ' - '} Ollama local server")
    print(f"  brain chosen with --brain auto: {rep['ai_backends']['auto_choice']}")
    print(f"  {'ok ' if rep['models']['face_yunet'] else ' - '} face model")
    print(f"  cached whisper models: {', '.join(rep['models']['whisper_cached']) or 'none yet'}")
    print(f"  output folder: {rep['output_folder']}")
    return 0 if rep["ok"] else 1


def _validate_project_dir(target: Path) -> dict:
    clips_file = target / "clips.json"
    if not clips_file.is_file():
        raise Problem(f"missing clips.json in {target}")
    data = read_json(clips_file)
    if not isinstance(data, dict) or not isinstance(data.get("clips"), list):
        raise Problem(f"invalid clips.json format in {target}")
    return qa.verify_project(target, check_signals=True)


def _execute_clip_sources(urls: list[str], opts, cfg: dict) -> tuple[list[dict], list[tuple[Path, Path]], list[tuple[str, str]]]:
    results, waiting, failed = [], [], []

    def one(src: str):
        try:
            try:
                return pipeline.process(src, opts, cfg)
            except brains.SignedOut as exc:
                if getattr(opts, "brain", "auto") != "auto":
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

    with ThreadPoolExecutor(max_workers=max(1, getattr(opts, "parallel", 2))) as pool:
        results = [r for r in pool.map(one, urls) if r]
    return results, waiting, failed


def print_found(found: list[dict]) -> None:
    print()
    for i, s in enumerate(found, 1):
        live = " LIVE" if s["live"] else ""
        views = f"{s['views']:,}" if s["views"] else "?"
        length = f"{s['seconds'] // 3600}h{s['seconds'] // 60 % 60:02d}m" if s["seconds"] else ""
        print(f"  {i}. {s['name'][:24]:24} {views:>11} views {length:>6}{live}  {s['title'][:60]}")
        print(f"     {s['url']}   ({s['from']})")
    print()


def _brand_dir() -> Path:
    d = DATA_DIR / "brand-kits"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _emit_json(payload: dict, json_out: bool) -> None:
    if json_out:
        print(json.dumps(payload, indent=2, default=str, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    opts = parser().parse_args(argv)
    json_out = bool(getattr(opts, "json_out", False))
    jsonl_events = bool(getattr(opts, "jsonl_events", False))
    set_output_mode(jsonl=jsonl_events, quiet=json_out and not jsonl_events)

    try:
        if opts.command == "doctor":
            return doctor(json_out=json_out)
        if opts.command == "setup":
            args = ["--profile", getattr(opts, "profile", "core")]
            if opts.current_env:
                args.append("--current-env")
            if getattr(opts, "download_models", False):
                args.append("--download-models")
            if opts.verify_smoke:
                args.append("--verify-smoke")
            return setup_env.main(args)
        if opts.command == "mcp":
            from . import mcp_server

            mcp_server.serve_stdio(
                allowed_roots=getattr(opts, "allow_dir", None) or None,
                data_dir=getattr(opts, "data_dir", None),
            )
            return 0
        if opts.command == "skill":
            if opts.skill_action == "export-bundle":
                z_p, s_p = skills.export_skill_bundle(Path(opts.out).expanduser() if opts.out else None)
                if json_out:
                    _emit_json({"ok": True, "zip": str(z_p), "sha256_file": str(s_p)}, True)
                else:
                    say(f"exported portable skill bundle -> {z_p}", "good")
                return 0

            raw_ag = getattr(opts, "agent", None)
            agent_list = (
                None
                if (not raw_ag or raw_ag.strip().lower() == "all")
                else [a.strip().lower() for a in raw_ag.split(",") if a.strip()]
            )
            home_p = Path(opts.home).expanduser() if getattr(opts, "home", None) else None
            proj_p = Path(opts.target).expanduser() if getattr(opts, "target", None) else None
            if opts.skill_action == "status":
                rows = skills.detect_installations(agents=agent_list, scope=opts.scope, home=home_p, project_dir=proj_p)
                exe_info = skills.resolve_safe_executable()
                if json_out:
                    _emit_json({"ok": True, "executable": exe_info, "installations": rows}, True)
                else:
                    print(f"Executable: {exe_info['cli_display']}")
                    for r in rows:
                        st = "INSTALLED" if r["installed"] else "not installed"
                        ver = f" v{r['installed_version']}" if r.get("installed_version") else ""
                        mcp_s = " +MCP" if r["mcp_registered"] else ""
                        print(f"  {r['agent']:12} [{r['scope']:7}] {st}{ver}{mcp_s} -> {r['skill_dir']}")
                return 0
            if opts.scope == "all":
                raise Problem("specify --scope user or --scope project for install/remove")
            if opts.skill_action == "install":
                res = skills.install_skill(
                    agents=agent_list,
                    scope=opts.scope,
                    home=home_p,
                    project_dir=proj_p,
                    with_mcp=bool(opts.with_mcp),
                    force=bool(opts.force),
                    dry_run=bool(opts.dry_run),
                )
                if json_out:
                    _emit_json(res, True)
                else:
                    for item in res["installed"]:
                        say(f"installed skill [{item['agent']}:{item['scope']}] -> {item['skill_dir']}", "good")
                return 0
            if opts.skill_action == "remove":
                res = skills.remove_skill(
                    agents=agent_list,
                    scope=opts.scope,
                    home=home_p,
                    project_dir=proj_p,
                    remove_mcp=bool(opts.with_mcp),
                    dry_run=bool(opts.dry_run),
                )
                if json_out:
                    _emit_json(res, True)
                else:
                    for item in res["removed"]:
                        say(f"removed [{item['agent']}:{item['scope']}] removed={item['skill_removed']}", "info")
                return 0
        if opts.command == "migrate":
            res = migration.migrate_legacy_data(
                target_dir=Path(opts.to_dir).expanduser() if opts.to_dir else _data_dir(),
                legacy_dir=Path(opts.from_dir).expanduser() if opts.from_dir else None,
                dry_run=bool(opts.dry_run),
            )
            if json_out:
                _emit_json(res, True)
            else:
                say(
                    f"migration {'preview' if opts.dry_run else 'complete'}: "
                    f"{len(res['copied'])} item(s) copied from {res['source_dir']} -> {res['target_dir']}",
                    "good",
                )
            return 0
        if opts.command == "studio":
            from .web.app import run_studio
            if opts.open:
                webbrowser.open(f"http://{opts.host}:{opts.port}")
            run_studio(host=opts.host, port=opts.port)
            return 0
        if opts.command == "status":
            projects = []
            if DATA_DIR.exists():
                for f in sorted(DATA_DIR.rglob("clips.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:20]:
                    if ".cache" in f.parts:
                        continue
                    data = read_json(f, {}) or {}
                    qa_rep = read_json(f.parent / "quality-report.json", {}) or {}
                    projects.append({
                        "folder": str(f.parent),
                        "title": (data.get("source") or {}).get("title"),
                        "clips": len(data.get("clips") or []),
                        "qa_passed": qa_rep.get("passed"),
                    })
            jobs: list[dict] = []
            try:
                db = store.JobStore(data_dir=DATA_DIR)
                try:
                    jobs = db.list_jobs(limit=20)
                finally:
                    db.close()
            except Exception:
                jobs = []
            if json_out:
                _emit_json({"workspace": str(DATA_DIR), "jobs": jobs, "projects": projects}, True)
            else:
                for j in jobs[:10]:
                    print(f"  [{j['status']:10}] {j['job_id']}  {j.get('stage') or '-'}  {j.get('title') or j['source']}")
                for p in projects:
                    print(f"  {p['clips']} clip(s)  {p['title'] or ''}  -> {p['folder']}")
                if not projects and not jobs:
                    print("  no projects yet in", DATA_DIR)
            return 0
        if opts.command == "cancel":
            db = store.JobStore(data_dir=DATA_DIR)
            try:
                ok = db.request_cancel(opts.job_id)
            finally:
                db.close()
            if not ok:
                raise Problem(f"job '{opts.job_id}' not found")
            if json_out:
                _emit_json({"ok": True, "job_id": opts.job_id, "status": "cancelling"}, True)
            else:
                say(f"cancellation requested for job {opts.job_id}", "warn")
            return 0
        if opts.command == "resume":
            need("ffmpeg", "Install ffmpeg.")
            dd = _data_dir()
            db = store.JobStore(data_dir=dd)
            try:
                job = db.get_job(opts.job_id)
            finally:
                db.close()
            if not job:
                raise Problem(f"job '{opts.job_id}' not found")
            resume_overrides = {}
            if getattr(opts, "tx_strategy", None):
                resume_overrides["tx_strategy"] = opts.tx_strategy
            cfg_saved = config.load({**(job.get("config") or {}), **resume_overrides, "_data_dir": str(dd)}, data_dir=dd)
            r_opts = SimpleNamespace(
                job_id=job["job_id"],
                topic=job.get("title") or job.get("mode") or "clips",
                focus=None,
                cookies=None,
                brain_resolved=brains.choose(getattr(opts, "brain", None) or "auto"),
                brain=getattr(opts, "brain", None) or "auto",
                model=None,
                section=None,
                new_only=False,
                fast=False,
                repick=False,
                keep_audio=False,
                resume=True,
                _resume_outdir=job.get("project_dir"),
                cam_box=None,
                out=None,
                tx_strategy=getattr(opts, "tx_strategy", None) or cfg_saved.get("tx_strategy"),
                captions=getattr(opts, "captions", None),
                highlights=getattr(opts, "highlights", None),
                snap_highlights=False,
            )
            res = pipeline.process(job["source"], r_opts, cfg_saved)
            if json_out:
                _emit_json({"ok": True, "resumed": True, **res, "outdir": str(res["outdir"])}, True)
            else:
                say(f"resumed {res['job_id']} -> {res['outdir']}", "good")
            return 0
        if opts.command == "live":
            need("ffmpeg", "Install ffmpeg.")
            if not opts.source and not opts.watch_dir:
                raise Problem("provide --source or --watch-dir for `cliptorx live`")
            cfg_live = config.load(data_dir=DATA_DIR)
            outdir = Path(opts.out).expanduser() if opts.out else live.live_default_outdir(DATA_DIR)
            trigger_p = Path(opts.trigger_file).expanduser() if opts.trigger_file else (outdir / "CLIP_NOW.txt")
            watch_p = Path(opts.watch_dir).expanduser() if opts.watch_dir else None
            clips_made = live.run_live_watcher(
                outdir=outdir,
                cfg=cfg_live,
                source=opts.source,
                watch_dir=watch_p,
                trigger_file=trigger_p,
                pre_sec=opts.pre,
                segment_sec=opts.segment_sec,
                auto_spike=bool(opts.auto_spike),
                max_iterations=opts.iterations,
            )
            if json_out:
                _emit_json({"ok": True, "outdir": str(outdir), "clips": clips_made}, True)
            else:
                say(f"live session ended: {len(clips_made)} clip(s) saved in {outdir}", "good")
            return 0
        if opts.command == "brand":
            dd = _data_dir()
            bdir = branding.brand_kits_dir(data_dir=dd)
            if opts.brand_action == "list":
                kits = [p.stem for p in sorted(bdir.glob("*.json"))]
                if json_out:
                    _emit_json({"brand_kits": kits, "dir": str(bdir)}, True)
                else:
                    print("Brand kits:", ", ".join(kits) if kits else "(none)")
                return 0
            if opts.brand_action == "create":
                handles = {
                    k: v
                    for k, v in (
                        ("youtube", opts.youtube),
                        ("instagram", opts.instagram),
                        ("tiktok", opts.tiktok),
                        ("twitch", opts.twitch),
                        ("kick", opts.kick),
                    )
                    if v
                }
                kit = schema.BrandingConfig(
                    enabled=True,
                    creator_name=opts.creator,
                    social_handles=handles,
                    logo_path=opts.logo,
                    intro_path=opts.intro,
                    outro_path=opts.outro,
                    call_to_action=schema.CallToActionConfig(
                        enabled=bool(opts.cta),
                        text=opts.cta or "Follow for more",
                    ),
                    watermark=schema.WatermarkConfig(enabled=True, position=opts.position, opacity=opts.opacity),
                )
                dest = branding.save_brand_kit(opts.name, kit.model_dump(mode="json"), data_dir=dd)
                if json_out:
                    _emit_json({"saved": str(dest), "brand": kit.model_dump(mode="json")}, True)
                else:
                    print(f"Saved brand kit '{opts.name}' -> {dest}")
                return 0
            if opts.brand_action == "show":
                data = branding.load_brand_kit(opts.name, data_dir=_data_dir())
                if not data:
                    raise Problem(f"brand kit '{opts.name}' not found")
                print(json.dumps(data, indent=2))
                return 0

        if opts.command in ("onboard", "profile"):
            dd = _data_dir()
            if opts.command == "profile":
                if opts.profile_action == "list":
                    items = creator.list_profiles(data_dir=dd)
                    active = creator.get_active_profile_name(data_dir=dd)
                    if json_out:
                        _emit_json({"active": active, "profiles": items, "dir": str(creator.profiles_dir(dd))}, True)
                    else:
                        print("Creator profiles:", ", ".join(p["slug"] for p in items) if items else "(none)")
                    return 0
                if opts.profile_action == "use":
                    prof = creator.set_active_profile(opts.profile_slug, data_dir=dd)
                    if json_out:
                        _emit_json({"active": prof.slug, "profile": prof.model_dump(mode="json")}, True)
                    else:
                        say(f"active creator profile -> {prof.slug}", "good")
                    return 0
                if opts.profile_action == "show":
                    prof = creator.load_profile(opts.profile_slug, data_dir=dd)
                    if not prof:
                        raise Problem(f"creator profile '{opts.profile_slug or 'active'}' not found")
                    if json_out:
                        _emit_json({"profile": prof.model_dump(mode="json")}, True)
                    else:
                        print(json.dumps(prof.model_dump(mode="json"), indent=2))
                    return 0
                if opts.profile_action == "missing":
                    prof = creator.load_profile(opts.profile_slug, data_dir=dd)
                    miss = creator.missing_onboarding_fields(prof)
                    if json_out:
                        _emit_json({"profile": prof.slug if prof else None, "missing": miss}, True)
                    else:
                        print("Missing fields:", ", ".join(miss) if miss else "(complete)")
                    return 0

            # onboard OR profile create
            existing = creator.load_profile(getattr(opts, "profile_slug", None) or getattr(opts, "slug", None), data_dir=dd)
            cname = getattr(opts, "creator_name", None)
            if opts.command == "onboard" and not cname and not getattr(opts, "non_interactive", False) and sys.stdin.isatty():
                if not existing or not existing.creator_name:
                    cname = input("Creator / channel name: ").strip()
            cname = cname or (existing.creator_name if existing else "") or "Creator"
            handles = dict(existing.social_handles) if existing else {}
            for plat in ("youtube", "instagram", "tiktok", "twitch", "kick"):
                val = getattr(opts, plat, None)
                if val:
                    handles[plat] = val
            slug_val = getattr(opts, "profile_slug", None) or getattr(opts, "slug", None) or (existing.slug if existing else cname)
            plats = [p.strip() for p in str(opts.platforms or "").split(",") if p.strip()]
            prof = creator.CreatorProfile(
                slug=slug_val,
                creator_name=cname,
                social_handles=handles,
                logo_path=opts.logo or (existing.logo_path if existing else None),
                preferred_mode=opts.mode,
                preferred_caption_language=opts.language,
                preferred_editing_style=opts.editing_style,
                cap_preset=opts.cap_preset,
                default_min_len=opts.min_len,
                default_max_len=opts.max_len,
                default_platforms=plats or ["youtube_shorts"],
                default_aspect=opts.aspect,
                default_bgm=opts.bgm or (existing.default_bgm if existing else None),
                default_bgm_db=opts.bgm_db,
                min_score=opts.min_score,
                watermark_pos=opts.position,
                watermark_opacity=opts.opacity,
                cta_text=opts.cta or (existing.cta_text if existing else None),
            )
            dest = creator.save_profile(prof, set_active=True, data_dir=dd)
            if getattr(opts, "set_default", False):
                config.save_user_settings({"profile": prof.slug}, data_dir=dd)
            miss = creator.missing_onboarding_fields(prof)
            if json_out:
                _emit_json({"ok": True, "saved": str(dest), "profile": prof.model_dump(mode="json"), "missing": miss}, True)
            else:
                say(f"saved creator profile '{prof.slug}' -> {dest}", "good")
            return 0

        if opts.command == "validate":
            target = Path(opts.target).expanduser()
            if target.is_dir():
                rep = _validate_project_dir(target)
            elif target.is_file():
                spec = schema.load_job_spec(target)
                rep = {"type": "job_spec", "valid": True, "file": str(target), "spec": spec.model_dump(mode="json")}
            else:
                raise Problem(f"target not found: {target}")
            if json_out:
                _emit_json(rep, True)
            else:
                print(f"VALID ({rep['type']}): {target}" if rep["valid"] else f"INVALID ({rep['type']}): {target}")
            return 0 if rep["valid"] else 1

        if opts.command == "rerender":
            cfg = config.load(data_dir=_data_dir())
            pdir = Path(opts.folder)
            overrides: dict = {"fast": opts.fast}
            if opts.cap_preset:
                overrides["cap_preset"] = opts.cap_preset
            if getattr(opts, "cap_size", None) is not None:
                overrides["cap_size"] = opts.cap_size
            if getattr(opts, "editing_style", None):
                overrides["editing_style"] = opts.editing_style
            if getattr(opts, "no_zoom", False):
                overrides["punch_zoom"] = False
                overrides["max_zooms"] = 0
            if getattr(opts, "no_bgm", False):
                overrides["bgm"] = ""
            if getattr(opts, "export_clean", False):
                overrides["export_clean"] = True
            if getattr(opts, "watermark", None) is not None:
                overrides["watermark"] = opts.watermark
            if getattr(opts, "watermark_pos", None):
                overrides["watermark_pos"] = opts.watermark_pos
            if opts.title is not None:
                overrides["title"] = opts.title
            if opts.layout:
                overrides["layout"] = opts.layout
            if opts.cam:
                overrides["cam"] = [float(v) for v in opts.cam.split(",")]
            if getattr(opts, "prompt", None):
                ref = review.apply_refinement_instruction(
                    pdir,
                    opts.prompt,
                    clip_id=opts.clip_id,
                    base_cfg=cfg,
                    data_dir=_data_dir(),
                    extra_overrides=overrides,
                    extend_sec=getattr(opts, "extend_sec", None),
                )
                if json_out:
                    _emit_json({"ok": True, "refined": ref}, True)
                else:
                    say(f"refined {opts.clip_id} ({'; '.join(ref['notes'])})", "good")
                return 0
            if getattr(opts, "extend_sec", None):
                cap_meta = (read_json(pdir / ".studio" / opts.clip_id / "captions.json", {}) or {}).get("meta") or {}
                cur_len = float(cap_meta.get("length") or 0.0)
                if cur_len > 0:
                    overrides["length"] = round(cur_len + float(opts.extend_sec), 2)
            res = produce.rerender_clip(pdir, opts.clip_id, overrides, cfg)
            if json_out:
                _emit_json({"ok": True, "clip": res}, True)
            else:
                say(f"re-rendered {res['file']} ({res['look']})", "good")
            return 0

        if opts.command == "render":
            need("ffmpeg", "Install ffmpeg.")
            pdir = Path(opts.project_dir).expanduser()
            clips_json = read_json(pdir / "clips.json")
            if not isinstance(clips_json, dict):
                raise Problem(f"missing or invalid clips.json in {pdir}")
            cfg = config.load()
            overrides = {"fast": opts.fast}
            if opts.cap_preset:
                overrides["cap_preset"] = opts.cap_preset
            if opts.layout:
                overrides["layout"] = opts.layout
            rendered = []
            for c in clips_json.get("clips") or []:
                cid = c.get("id") or Path(c.get("file", "")).stem
                if opts.clip_id and cid != opts.clip_id:
                    continue
                rendered.append(produce.rerender_clip(pdir, cid, overrides, cfg))
            if json_out:
                _emit_json({"ok": True, "rendered": rendered}, True)
            else:
                say(f"rendered {len(rendered)} clip(s) in {pdir}", "good")
            return 0

        if opts.command == "review":
            pdir = Path(opts.project_dir).expanduser()
            clips_json = read_json(pdir / "clips.json")
            if not isinstance(clips_json, dict) or not isinstance(clips_json.get("clips"), list):
                raise Problem(f"missing or invalid clips.json in {pdir}")
            cfg = config.load(data_dir=_data_dir())
            refinement_res = None
            if getattr(opts, "prompt", None):
                need("ffmpeg", "Install ffmpeg.")
                refinement_res = review.apply_refinement_instruction(
                    pdir,
                    opts.prompt,
                    clip_id=opts.clip_id,
                    base_cfg=cfg,
                    data_dir=_data_dir(),
                )
                clips_json = read_json(pdir / "clips.json") or clips_json
            requested_fixes = [f.strip() for f in str(opts.fix or "").split(",") if f.strip()]
            packets = []
            fixes_applied = []
            for c in clips_json["clips"]:
                cid = str(c.get("id") or Path(str(c.get("file") or "")).stem)
                if opts.clip_id and cid != opts.clip_id:
                    continue
                pkt = review.generate_clip_review(pdir, c, cfg=cfg)
                packets.append(pkt)
                adj = requested_fixes or (pkt.get("recommended_fixes", []) if opts.auto_fix else [])
                if adj:
                    need("ffmpeg", "Install ffmpeg.")
                    fixes_applied.append(
                        review.apply_review_adjustments(
                            pdir,
                            cid,
                            adj,
                            cfg,
                            max_attempts=max(1, int(opts.max_attempts)),
                        )
                    )
            refreshed = read_json(pdir / "clips.json", {}) or {}
            review.populate_publish_folder(pdir, refreshed.get("clips") or clips_json["clips"])
            cov = refreshed.get("covered") or clips_json.get("covered") or [0.0, 0.0]
            summary_p = review.write_project_summary(
                pdir,
                refreshed.get("source") or clips_json.get("source") or {"name": pdir.name, "url": ""},
                refreshed.get("clips") or clips_json["clips"],
                cfg=cfg,
                lo=float(cov[0] or 0.0) if len(cov) == 2 else 0.0,
                hi=float(cov[1] or 0.0) if len(cov) == 2 else 0.0,
            )
            if json_out:
                _emit_json({"ok": True, "refined": refinement_res, "reviews": packets, "fixes": fixes_applied, "summary": str(summary_p)}, True)
            else:
                say(f"reviewed {len(packets)} clip(s) -> {summary_p}", "good")
            return 0

        if opts.command == "run":
            spec = schema.load_job_spec(opts.job_file)
            if opts.dry_run:
                _emit_json({"ok": True, "dry_run": True, "job": spec.model_dump(mode="json")}, True)
                if not json_out:
                    print(json.dumps(spec.model_dump(mode="json"), indent=2))
                return 0
            need("ffmpeg", "Install ffmpeg.")
            sources = [inp.source for inp in spec.inputs]
            if not sources:
                raise Problem("job spec has no inputs")
            if any(not media.is_local_source(s) for s in sources):
                need("yt-dlp", "Run `cliptorx setup` first.")
            cfg = spec.to_cfg()
            run_opts = SimpleNamespace(
                topic=spec.clipping.topic,
                focus=spec.clipping.focus,
                cookies=None,
                brain_resolved=brains.choose(spec.ai.provider),
                brain=spec.ai.provider,
                model=spec.ai.model,
                section=spec.inputs[0].section if len(spec.inputs) == 1 else None,
                new_only=False,
                fast=spec.hardware.fast_encode,
                repick=False,
                keep_audio=False,
                cam_box=spec.editing.cam,
                out=spec.output_dir,
                parallel=spec.hardware.concurrency,
            )
            emit_event("job_start", sources=sources, mode=spec.clipping.mode)
            results, waiting, failed = _execute_clip_sources(sources, run_opts, cfg)
            payload = {
                "ok": not (failed and not results) and not waiting,
                "results": [{**r, "outdir": str(r["outdir"])} for r in results],
                "waiting": [[str(q), str(a)] for q, a in waiting],
                "failed": failed,
            }
            if json_out:
                _emit_json(payload, True)
            if waiting:
                return AGENT_EXIT
            return 1 if (failed and not results) else 0

        need("ffmpeg", "Install ffmpeg (macOS: brew install ffmpeg, Windows: winget install Gyan.FFmpeg).")

        if opts.command == "analyze":
            src = opts.source
            is_local = media.is_local_source(src)
            if not is_local:
                need("yt-dlp", "Run `cliptorx setup` first.")
            cfg = config.load({
                "language": getattr(opts, "language", None),
                "scan_model": getattr(opts, "scan_model", None),
                "tx_strategy": getattr(opts, "tx_strategy", None),
                "clips": opts.clips,
            })
            work = pipeline.work_dir(src)
            args = [] if is_local else media.ytdlp_args(src, opts.cookies)
            meta = media.metadata(src, args, work)
            live_flag = meta.get("live_status") == "is_live"
            lang_pref = cfg.get("language")
            romanize_scan = bool(cfg.get("romanize")) or (str(lang_pref or "").lower() == "hinglish")
            parsed_caps = None
            tx_used = "audio_whisper_scan"
            if getattr(opts, "captions", None):
                parsed_caps = transcribe.parse_external_captions(opts.captions, language_hint=lang_pref, romanize=romanize_scan)
            elif not is_local and not live_flag and cfg.get("tx_strategy") in ("auto", "captions_assist"):
                cpath, cauto, _ = media.fetch_remote_captions(src, args, work, meta, preferred_lang=lang_pref)
                if cpath:
                    try:
                        parsed_caps = transcribe.parse_external_captions(cpath, language_hint=lang_pref, romanize=romanize_scan, is_auto_hint=cauto)
                    except Problem:
                        parsed_caps = None
            total = float(meta.get("duration") or 0.0)
            audio = None
            if is_local or total <= 0.0:
                audio = media.audio(src, args, work, live=live_flag, meta=meta)
                total = probe(audio)["duration"] or total
            lo, hi = pipeline.section_bounds(opts, total, work)
            if parsed_caps is not None:
                vrep = transcribe.validate_caption_track(parsed_caps, total, lo, hi)
                if vrep["usable_for_discovery"]:
                    tx_used = "external_captions" if getattr(opts, "captions", None) else "captions_assist"
                    heard = transcribe.heard_from_captions(parsed_caps, total, lo, hi, audio_path=audio)
                elif getattr(opts, "captions", None):
                    raise Problem(f"supplied --captions failed validation: {vrep['reason']}")
                else:
                    parsed_caps = None
            if parsed_caps is None:
                if audio is None:
                    audio = media.audio(src, args, work, live=live_flag, meta=meta)
                    total = probe(audio)["duration"] or total
                    lo, hi = pipeline.section_bounds(opts, total, work)
                hint = transcribe.build_initial_prompt(opts.topic, meta["name"], meta["title"], cfg.get("vocabulary"))
                heard = transcribe.scan(audio, total, lo, hi, work, cfg, prompt_hint=hint)
            spike_db = transcribe.spikes(heard["volume"])
            chat = transcribe.chat_speed(src, args, work, meta, cfg)
            video = {"title": meta["title"], "name": meta["name"], "url": src, "topic": opts.topic or opts.mode, "focus": None}
            picks = highlights.pick(heard, spike_db, chat, lo, hi, work, cfg, video, brains.choose(opts.brain), opts.model)
            analysis = {
                "source": meta,
                "covered": [lo, hi],
                "detected_language": heard["language"],
                "tx_strategy_used": tx_used,
                "word_count": len(heard["words"]),
                "picks": picks,
                "words": heard["words"],
            }
            if opts.out:
                write_json(opts.out, analysis)
            if json_out:
                _emit_json(analysis, True)
            else:
                print(f"\n{meta['title']} ({heard['language']}, {len(heard['words'])} words) -> {len(picks)} candidate(s)")
                for i, pk in enumerate(picks, 1):
                    print(f"  {i}. [{pk['score']}] {pk['start']:.1f}s-{pk['end']:.1f}s  {pk.get('title') or pk.get('type')}")
            return 0

        # `find` or `clip`
        spec = None
        if getattr(opts, "prompt", None):
            spec = schema.job_spec_from_prompt(
                opts.prompt,
                sources=list(getattr(opts, "urls", [])),
                profile=getattr(opts, "profile", None),
                data_dir=_data_dir(),
            )
            if getattr(opts, "mode", None):
                spec.clipping.mode = opts.mode
            if getattr(opts, "topic", None):
                spec.clipping.topic = opts.topic
            if getattr(opts, "clips", None) is not None:
                spec.clipping.clips = opts.clips
            if getattr(opts, "cap_preset", None):
                spec.editing.cap_preset = opts.cap_preset
            if getattr(opts, "layout", None):
                spec.editing.layout = opts.layout
            if getattr(opts, "language", None):
                spec.transcription.language = opts.language
            if getattr(opts, "watermark", None):
                spec.branding.enabled = True
                spec.branding.watermark.enabled = True
                spec.branding.watermark.text = opts.watermark
            if getattr(opts, "save_job", None):
                schema.dump_job_spec(spec, opts.save_job)
            if getattr(opts, "dry_run", False):
                _emit_json({"ok": True, "dry_run": True, "job": spec.model_dump(mode="json")}, True)
                if not json_out:
                    print(json.dumps(spec.model_dump(mode="json"), indent=2))
                return 0

        base_cfg = spec.to_cfg(data_dir=_data_dir()) if spec else {}
        platforms_raw = getattr(opts, "platforms", None)
        platforms_list = [p.strip() for p in platforms_raw.split(",") if p.strip()] if platforms_raw else None
        cli_overrides = {
            k: v
            for k, v in {
                "search_when": getattr(opts, "when", None),
                "mode": getattr(opts, "mode", None),
                "clips": getattr(opts, "clips", None),
                "layout": getattr(opts, "layout", None),
                "game_preset": getattr(opts, "game_preset", None),
                "watermark_mode": getattr(opts, "watermark_mode", None),
                "aspect": getattr(opts, "aspect", None),
                "cap_preset": getattr(opts, "cap_preset", None),
                "editing_style": getattr(opts, "editing_style", None),
                "lower_third": getattr(opts, "lower_third", None),
                "title_style": getattr(opts, "title_style", None),
                "scan_model": getattr(opts, "scan_model", None),
                "caption_model": getattr(opts, "caption_model", None),
                "tx_strategy": getattr(opts, "tx_strategy", None),
                "min_len": getattr(opts, "min_len", None),
                "max_len": getattr(opts, "max_len", None),
                "min_score": getattr(opts, "min_score", None),
                "quality_mode": getattr(opts, "quality_mode", None),
                "language": getattr(opts, "language", None),
                "audio_track": getattr(opts, "audio_track", None),
                "diarize": getattr(opts, "diarize", None),
                "dual_language": getattr(opts, "dual_language", None),
                "speaker_colors": getattr(opts, "speaker_colors", None),
                "punch_zoom": getattr(opts, "punch_zoom", None),
                "jump_cuts": getattr(opts, "jump_cuts", None),
                "color_preset": getattr(opts, "color_preset", None),
                "fade_io": getattr(opts, "fade_io", None),
                "progress_bar": getattr(opts, "progress_bar", None),
                "speed_factor": getattr(opts, "speed_factor", None),
                "profile": getattr(opts, "profile", None),
                "brand_kit": getattr(opts, "brand_kit", None),
                "watermark": getattr(opts, "watermark", None),
                "logo_path": getattr(opts, "logo_path", None),
                "intro_path": getattr(opts, "intro_path", None),
                "outro_path": getattr(opts, "outro_path", None),
                "cta_text": getattr(opts, "cta_text", None),
                "bgm": getattr(opts, "bgm", None),
                "audio_denoise": getattr(opts, "audio_denoise", None),
                "audio_compress": getattr(opts, "audio_compress", None),
                "profanity_mute": getattr(opts, "profanity_mute", None),
                "export_clean": getattr(opts, "export_clean", None),
                "export_platforms": platforms_list,
                "export_vtt": getattr(opts, "export_vtt", None),
            }.items()
            if v is not None
        }
        spec_explicit = {
            k: base_cfg[k]
            for k in (base_cfg.get("_explicit") or [])
            if k in base_cfg and not str(k).startswith("_")
        } if spec else {}
        merged_input = {**spec_explicit, **cli_overrides}
        opts.explicit_keys = sorted(merged_input.keys())
        cfg = config.load(merged_input, data_dir=_data_dir())
        if getattr(opts, "profile", None):
            cfg = creator.resolve_profile_defaults(cfg, data_dir=_data_dir())
        words = keywords_for(opts.topic, opts.keywords)

        if opts.command == "find":
            need("yt-dlp", "Run `cliptorx setup` first.")
            if not opts.topic and not opts.search:
                raise Problem("provide --topic (or --search words)")
            found = discover.find(opts.topic, words, cfg, opts.count, opts.search, opts.cookies)
            if not found:
                raise Problem(
                    f"nothing found. Try --when week, other --keywords, or add creators to {DATA_DIR / 'watchlist.txt'}"
                )
            if json_out:
                _emit_json({"streams": found}, True)
            else:
                print_found(found)
            return 0

        urls = list(opts.urls)
        if opts.find:
            need("yt-dlp", "Run `cliptorx setup` first.")
            if not opts.topic:
                raise Problem("--find requires --topic")
            found = discover.find(opts.topic, words, cfg, opts.count, opts.search, opts.cookies)
            if not json_out:
                print_found(found)
            urls += [s["url"] for s in found]
        if not urls:
            raise Problem("provide stream URL(s), local video path(s), or --find --topic \"...\"")
        urls = media.expand_inputs(urls)

        if any(not media.is_local_source(u) for u in urls):
            need("yt-dlp", "Run `cliptorx setup` first.")

        if spec and not opts.topic:
            opts.topic = spec.clipping.topic
        if spec and not opts.focus:
            opts.focus = spec.clipping.focus

        opts.cam_box = None
        if opts.cam:
            try:
                opts.cam_box = tuple(float(v) for v in opts.cam.split(","))
                assert len(opts.cam_box) == 4
            except (ValueError, AssertionError):
                raise Problem("--cam requires four comma-separated numbers: x,y,w,h") from None

        brain_choice = opts.brain or (spec.ai.provider if spec else "auto")
        opts.brain_resolved = brains.choose(brain_choice)
        opts.brain = brain_choice
        say(f"moments picked by: {opts.brain_resolved} | captions: {cfg['cap_preset']} | lang: {cfg['language']}", "info")
        emit_event("job_start", sources=urls, brain=opts.brain_resolved)

        results, waiting, failed = _execute_clip_sources(urls, opts, cfg)
        payload = {
            "ok": not (failed and not results) and not waiting,
            "results": [{**r, "outdir": str(r["outdir"])} for r in results],
            "waiting": [[str(q), str(a)] for q, a in waiting],
            "failed": failed,
        }
        emit_event("job_done", ok=payload["ok"], clips=sum(len(r["clips"]) for r in results))

        if json_out:
            _emit_json(payload, True)
        else:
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
        if waiting:
            return AGENT_EXIT
        if failed and not results:
            return 1
        return 0
    except Problem as exc:
        if json_out:
            _emit_json({"ok": False, "error": str(exc)}, True)
        else:
            say(str(exc), "bad")
        return 1
    except KeyboardInterrupt:
        print("\nstopped. Run the same command again to resume.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
