"""Listen to the stream locally: Whisper transcript, a per-second volume curve and (on
YouTube replays) how fast chat moved. The audio is handled in fixed blocks aligned to
stream time, each cached on disk, so re-runs and --section runs reuse earlier work."""

import json
import os
import re
import threading
import unicodedata

import numpy as np

from .common import MODELS, Problem, decode, read_json, run, say, write_json

os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

_models = {}
_models_lock = threading.Lock()
RATE = 16000
_CACHE_V = 2

_LANG_PROMPTS = {
    "hi": "नमस्ते।",
    "hinglish": "Haan, ok, let's go! Mouse aur keyboard use karna nahi aata, stream pe timer lagao.",
    "mr": "नमस्कार।",
    "ta": "வணக்கம்.",
    "te": "నమస్కారం.",
    "ko": "안녕하세요.",
}

_HALLUCINATION_PHRASES = {
    "thank you for watching", "thanks for watching", "please subscribe",
    "subscribe to my channel", "subtitles by", "amara.org", "you",
}

_DEVANAGARI_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "क़": "q",
    "ख़": "kh", "ग़": "gh", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
_DEVANAGARI_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
}
_DEVANAGARI_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ं": "n", "ँ": "n", "ः": "h", "्": "",
}


def _romanize_text(text: str) -> str:
    """Transliterate Devanagari tokens into readable Roman script while leaving English intact."""
    if not any("\u0900" <= ch <= "\u097f" for ch in text):
        return text
    out = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if nxt == "़" and (ch + nxt) in _DEVANAGARI_CONSONANTS:
            ch = ch + nxt
            i += 1
            nxt = text[i + 1] if i + 1 < n else ""
        if ch in _DEVANAGARI_CONSONANTS:
            out.append(_DEVANAGARI_CONSONANTS[ch])
            if nxt in _DEVANAGARI_MATRAS:
                out.append(_DEVANAGARI_MATRAS[nxt])
                i += 1
            elif nxt not in ("", " ", ",", ".", "!", "?", "।", "्") and (i + 2 < n and text[i + 2] not in ("", " ", ",", ".", "!", "?", "।")):
                # Preserve medial schwa only when followed by another syllable inside the word
                out.append("a")
        elif ch in _DEVANAGARI_VOWELS:
            out.append(_DEVANAGARI_VOWELS[ch])
        elif ch in _DEVANAGARI_MATRAS:
            out.append(_DEVANAGARI_MATRAS[ch])
        elif ch == "।":
            out.append(".")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _resolve_hw(device: str = "auto", compute_type: str = "auto") -> tuple[str, str]:
    dev = (device or "auto").lower()
    ctype = (compute_type or "auto").lower()
    if dev == "auto":
        try:
            import ctranslate2
            dev = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:
            dev = "cpu"
    if ctype == "auto":
        ctype = "float16" if dev == "cuda" else "int8"
    return dev, ctype


def whisper(name, device="auto", compute_type="auto"):
    """One shared model per (size, device, compute_type) with graceful CPU fallback."""
    dev, ctype = _resolve_hw(device, compute_type)
    key = (name, dev, ctype)
    with _models_lock:
        if key not in _models:
            from faster_whisper import WhisperModel
            threads = min(6, max(2, (os.cpu_count() or 4) // 2))
            say(f"loading Whisper '{name}' ({dev}/{ctype})...", "step")
            try:
                _models[key] = WhisperModel(
                    name, device=dev, compute_type=ctype,
                    cpu_threads=threads, num_workers=2,
                    download_root=str(MODELS / "whisper"),
                )
            except Exception as exc:
                if dev != "cpu":
                    say(f"CUDA unavailable ({str(exc)[:60]}); falling back to CPU int8", "warn")
                    fb_key = (name, "cpu", "int8")
                    if fb_key not in _models:
                        _models[fb_key] = WhisperModel(
                            name, device="cpu", compute_type="int8",
                            cpu_threads=threads, num_workers=2,
                            download_root=str(MODELS / "whisper"),
                        )
                    return _models[fb_key]
                raise
        return _models[key]


def _prepare_audio(samples: np.ndarray, enhance: bool = True) -> np.ndarray:
    arr = np.asarray(samples, dtype=np.float32)
    if not enhance or len(arr) < 160:
        return arr
    arr = arr - float(np.mean(arr))
    rms = float(np.sqrt(np.mean(arr * arr)))
    if 1e-4 < rms < 0.06:
        gain = min(6.0, 0.08 / rms)
        arr = np.clip(arr * gain, -0.98, 0.98)
    return arr


def _build_prompt(lang_opt: str | None, cfg: dict | None) -> tuple[str | None, str | None]:
    raw_lang = (lang_opt or "").strip().lower() or None
    # For Hinglish, Whisper "en" + Romanized Hinglish prompt preserves English words (mouse, use) & natural Hindi (karna, nahi)
    w_lang = "en" if raw_lang == "hinglish" else raw_lang
    parts: list[str] = []
    if raw_lang in _LANG_PROMPTS:
        parts.append(_LANG_PROMPTS[raw_lang])
    vocab = (cfg or {}).get("vocabulary") or []
    if vocab:
        parts.append(", ".join(str(v).strip() for v in vocab if str(v).strip())[:160])
    prompt = " ".join(parts).strip() or None
    return w_lang, prompt


def transcribe(model_name, samples, language=None, offset=0.0, cfg=None):
    """[{s, e, w}] word timings (seconds + offset) and the detected language."""
    np.seterr(all="ignore")
    cfg = cfg or {}
    dev = str(cfg.get("device", "auto"))
    ctype = str(cfg.get("compute_type", "auto"))
    enhance = bool(cfg.get("speech_enhance", True))
    filter_hal = bool(cfg.get("hallucination_filter", True))
    want_roman = bool(cfg.get("romanize", False))

    w_lang, init_prompt = _build_prompt(language, cfg)
    pcm = _prepare_audio(samples, enhance=enhance)
    resolved_dev, _ = _resolve_hw(dev, ctype)
    beam = 2 if (model_name == "tiny" and resolved_dev == "cpu") else 5

    segments, info = whisper(model_name, device=dev, compute_type=ctype).transcribe(
        pcm,
        language=w_lang,
        initial_prompt=init_prompt,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 350, "speech_pad_ms": 200},
        beam_size=beam,
        condition_on_previous_text=False,
        repetition_penalty=1.05,
    )
    words = []
    for seg in segments:
        if filter_hal:
            no_sp = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
            avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
            seg_txt = re.sub(r"[^\w\s.]", "", (seg.text or "").strip().lower())
            if no_sp > 0.72 and avg_lp < -1.15:
                continue
            if no_sp > 0.45 and seg_txt in _HALLUCINATION_PHRASES:
                continue
        for w in seg.words or []:
            text = unicodedata.normalize("NFC", w.word.strip())
            if not text:
                continue
            if want_roman:
                text = _romanize_text(text)
            # Collapse >=3 consecutive identical word repetitions from decode loops
            if filter_hal and len(words) >= 2 and words[-1]["w"].lower() == text.lower() and words[-2]["w"].lower() == text.lower():
                continue
            words.append({"s": round(w.start + offset, 2), "e": round(w.end + offset, 2), "w": text})
    return words, info.language


def _volume(samples):
    """dB per whole second."""
    n = len(samples) // RATE
    if not n:
        return []
    sec = samples[: n * RATE].reshape(n, RATE)
    return (20 * np.log10(np.sqrt(np.mean(sec ** 2, axis=1)) + 1e-5)).round(1).tolist()


def scan(audio, total, lo, hi, work, cfg, live=False):
    """Words and per-second volume for [lo, hi) of the stream."""
    size = cfg["block_minutes"] * 60
    folder = work / "blocks"
    folder.mkdir(exist_ok=True)
    first, last = int(lo // size), int(max(lo, hi - 0.01) // size)
    # Language is detected per block unless the user set one: streamers switch languages,
    # and locking the first detection onto the whole stream garbles everything after it.
    language = cfg["language"]
    words, volume = [], {}
    count = last - first + 1
    say(f"listening to {(hi - lo) / 60:.0f} min of audio ({count} block(s) of "
        f"{cfg['block_minutes']} min)...", "step")
    for n, b in enumerate(range(first, last + 1), 1):
        path = folder / f"{b:04d}.json"
        start = b * size
        length = min(size, total - start)
        if length <= 1:
            continue
        block = read_json(path)
        cache_ok = (
            block
            and (block.get("length", 0) + 1 >= length)
            and block.get("cache_v") == _CACHE_V
            and block.get("scan_model") == cfg["scan_model"]
            and block.get("language_cfg") == language
            and bool(block.get("speech_enhance", True)) == bool(cfg.get("speech_enhance", True))
            and bool(block.get("hallucination_filter", True)) == bool(cfg.get("hallucination_filter", True))
        )
        if not cache_ok:
            samples = decode(audio, RATE, start, length)
            got, lang = transcribe(cfg["scan_model"], samples, language, offset=start, cfg=cfg)
            block = {
                "cache_v": _CACHE_V,
                "scan_model": cfg["scan_model"],
                "language_cfg": language,
                "speech_enhance": bool(cfg.get("speech_enhance", True)),
                "hallucination_filter": bool(cfg.get("hallucination_filter", True)),
                "length": length,
                "words": got,
                "volume": _volume(samples),
                "language": lang,
            }
            if not (live and length < size):
                write_json(path, block)
        words += [w for w in block["words"] if lo <= w["s"] < hi]
        for i, db in enumerate(block["volume"]):
            volume[start + i] = db
        say(f"  heard {n}/{count}", "info")
    if not words:
        raise Problem("no speech was found in this part of the stream")
    secs = int(np.ceil(total))
    # seconds outside the scanned part get the typical level, so the edges of a --section
    # don't look like huge volume jumps
    typical = float(np.median(list(volume.values()))) if volume else -40.0
    curve = np.full(secs, typical, dtype=np.float32)
    for t, db in volume.items():
        if t < secs:
            curve[t] = db
    return {"words": words, "language": language, "volume": curve}


def spikes(curve, window=180):
    """How many dB each second sits above the typical level of the minutes around it."""
    v = np.asarray(curve, dtype=np.float32)
    if len(v) < 10:
        return np.zeros_like(v)
    step = 5
    coarse = v[::step]
    half = max(1, window // step // 2)
    pad = np.pad(coarse, half, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(pad, 2 * half + 1)
    base = np.repeat(np.percentile(windows, 60, axis=1), step)[: len(v)]
    return np.clip(v - base, 0, None)


def chat_speed(url, args, work, meta, cfg):
    """Chat messages per 10 s from a YouTube live replay, or None."""
    if not cfg["chat_replay"] or "youtube" not in str(meta.get("extractor_key", "")).lower():
        return None
    if meta.get("live_status") not in ("was_live", "post_live"):
        return None
    cached = work / "chat.json"
    if cached.exists():
        return read_json(cached)
    say("reading the chat replay (shows where the audience reacted)...", "step")
    try:
        run(["yt-dlp", *args, "--skip-download", "--write-subs", "--sub-langs", "live_chat",
             "-o", str(work / "chat"), url], timeout=cfg["chat_timeout"])
    except Problem as exc:
        say(f"chat replay skipped ({str(exc)[:80]})", "warn")
    files = sorted(work.glob("chat*.live_chat.json*"))
    if not files:
        write_json(cached, None)
        return None
    counts = {}
    with open(files[0], encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            try:
                item = json.loads(line)["replayChatItemAction"]
                bucket = int(item.get("videoOffsetTimeMsec", 0)) // 10000
            except (ValueError, KeyError, TypeError):
                continue
            counts[bucket] = counts.get(bucket, 0) + len(item.get("actions") or [1])
    for f in files:
        f.unlink(missing_ok=True)
    if not counts:
        write_json(cached, None)
        return None
    rate = [0] * (max(counts) + 1)
    for k, n in counts.items():
        rate[k] = n
    write_json(cached, rate)
    say(f"chat replay: {sum(rate):,} messages", "good")
    return rate
