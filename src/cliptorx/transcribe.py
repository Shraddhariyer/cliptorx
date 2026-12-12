"""Accurate local transcription, word-token cleanup, Hinglish romanization, and audio signals.

Improvements over naive Whisper pipelines:
  - Auto-detects CUDA GPU when available (with CPU int8 fallback) and uses stronger defaults
  - Injects topic/creator/vocabulary via Whisper `initial_prompt` for proper-noun accuracy
  - Applies speech-focused audio preprocessing (bandpass + dynamic normalization)
  - Locks stream language consistently instead of flipping randomly on short noisy clips
  - Supports `hinglish` mode: transliterates Devanagari tokens to natural Romanized Hinglish
    while keeping English words intact
  - Merges split BPE subwords, contractions ("don" + "'t" -> "don't"), and punctuation
  - Filters Whisper silence hallucinations, repetition loops, and enforces monotonic timings
  - Applies user glossaries and supports sequence-aligned caption text edits
"""

from __future__ import annotations

import difflib
import json
import os
import re
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .common import Problem, decode, model_path, probe, read_json, run, say, writable_models_dir, write_json
from .security import validate_remote_url

os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

_models: dict[tuple[str, str, str], object] = {}
_models_lock = threading.Lock()
RATE = 16000

# Common Whisper phantom hallucinations during music/silence
PHANTOM_PHRASES = (
    "thank you for watching",
    "thanks for watching",
    "subscribe to my channel",
    "please subscribe",
    "subtitles by",
    "amara.org",
    "mbc news",
    "all rights reserved",
    "copyright",
    "transcribed by",
    "captioned by",
)

_CONTRACTION_PARTS = {
    "'t", "n't", "'s", "'m", "'re", "'ve", "'ll", "'d",
    "’t", "n’t", "’s", "’m", "’re", "’ve", "’ll", "’d",
}
_TRAILING_PUNCT_RE = re.compile(r"^[,.;:!?।॥。！？؟%…\)\]\}\"”’]+$")
_OPEN_PREFIX_RE = re.compile(r"[\(\[\{\"“‘\-/]$")

# ---------------------------------------------------------------------------
# Devanagari -> Conversational Roman Hinglish transliterator
# ---------------------------------------------------------------------------

_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    "ऑ": "o", "ऍ": "e",
}

_MATRAS = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ॉ": "o", "ॅ": "e",
}

_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "ळ": "l",
}

_NUKTA_CONSONANTS = {
    ("क", "\u093c"): "q",
    ("ख", "\u093c"): "kh",
    ("ग", "\u093c"): "gh",
    ("ज", "\u093c"): "z",
    ("ड", "\u093c"): "r",
    ("ढ", "\u093c"): "rh",
    ("फ", "\u093c"): "f",
    ("य", "\u093c"): "y",
}

_HINGLISH_IRREGULARS = {
    "मैं": "main",
    "में": "mein",
    "हूँ": "hoon",
    "हूं": "hoon",
    "है": "hai",
    "हैं": "hain",
    "और": "aur",
    "को": "ko",
    "से": "se",
    "की": "ki",
    "का": "ka",
    "के": "ke",
    "ये": "ye",
    "यह": "yeh",
    "वो": "wo",
    "वह": "woh",
    "क्या": "kya",
    "क्यों": "kyon",
    "क्योंकि": "kyunki",
    "नहीं": "nahi",
    "नही": "nahi",
    "भाई": "bhai",
    "यार": "yaar",
    "अरे": "are",
    "ठीक": "thik",
    "बहुत": "bahut",
    "थोड़ा": "thoda",
    "थोडा": "thoda",
    "ज़्यादा": "zyada",
    "ज्यादा": "zyada",
    "कुछ": "kuch",
    "सब": "sab",
    "अभी": "abhi",
    "कभी": "kabhi",
    "यहाँ": "yahan",
    "यहां": "yahan",
    "वहाँ": "wahan",
    "वहां": "wahan",
    "कहाँ": "kahan",
    "कहां": "kahan",
    "कैसे": "kaise",
    "कैसा": "kaisa",
    "कैसी": "kaisi",
    "कौन": "kaun",
    "किस": "kis",
    "इस": "is",
    "उस": "us",
    "हम": "hum",
    "तुम": "tum",
    "आप": "aap",
    "मेरा": "mera",
    "मेरी": "meri",
    "मेरे": "mere",
    "तेरा": "tera",
    "तेरी": "teri",
    "तेरे": "tere",
    "उसका": "uska",
    "उसकी": "uski",
    "उसके": "uske",
    "हमारा": "hamara",
    "तुम्हारा": "tumhara",
    "कोई": "koi",
    "होगा": "hoga",
    "होगी": "hogi",
    "होंगे": "honge",
    "था": "tha",
    "थी": "thi",
    "थे": "the",
    "रहा": "raha",
    "रही": "rahi",
    "रहे": "rahe",
    "गया": "gaya",
    "गयी": "gayi",
    "गई": "gayi",
    "गए": "gaye",
    "दिया": "diya",
    "लिया": "liya",
    "किया": "kiya",
    "हुआ": "hua",
    "हुई": "hui",
    "हुए": "hue",
    "बोल": "bol",
    "बोला": "bola",
    "देख": "dekh",
    "देखो": "dekho",
    "कर": "kar",
    "करो": "karo",
    "चलो": "chalo",
    "अच्छा": "accha",
    "सही": "sahi",
    "गलत": "galat",
    "मज़ा": "maza",
    "मजा": "maza",
    "पता": "pata",
    "वापस": "wapas",
    "जल्दी": "jaldi",
    "पहले": "pehle",
    "बाद": "baad",
    "साथ": "saath",
    "सिर्फ": "sirf",
    "लेकिन": "lekin",
    "मगर": "magar",
    "तो": "toh",
    "भी": "bhi",
    "ही": "hi",
    "पर": "par",
    "तक": "tak",
    "अगर": "agar",
    "जब": "jab",
    "तब": "tab",
    "फिर": "phir",
    "एक": "ek",
    "दो": "do",
    "तीन": "teen",
    "हाँ": "haan",
    "अबे": "abe",
    "गज़ब": "gazab",
    "गजब": "gazab",
    "कमाल": "kamaal",
    "पागल": "pagal",
    "बिल्कुल": "bilkul",
    "शायद": "shayad",
    "दोस्त": "dost",
    "मतलब": "matlab",
    "रुक": "ruk",
    "भाग": "bhaag",
    "मार": "maar",
    "चुप": "chup",
    "बोलो": "bolo",
    "मस्ती": "masti",
    "असली": "asli",
    "नकली": "nakli",
    "पक्का": "pakka",
    "बंदा": "banda",
    "बंदे": "bande",
    "समझे": "samjhe",
    "जबरदस्त": "zabardast",
    "ज़बरदस्त": "zabardast",
    "कहना": "kehna",
    "लगा": "laga",
    "लगी": "lagi",
    "लगे": "lage",
    "मिला": "mila",
    "मिली": "mili",
    "कब": "kab",
    "हर": "har",
    "यानी": "yaani",
    "बचा": "bacha",
    "जीता": "jeeta",
    "हारा": "haara",
    "खेल": "khel",
    "खेलो": "khelo",
}

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]+")
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _transliterate_dev_word(word: str) -> str:
    word = word.translate(_DEV_DIGITS)
    if word in _HINGLISH_IRREGULARS:
        return _HINGLISH_IRREGULARS[word]

    # Tokenize into consonant+nukta or single chars
    units: list[str] = []
    i = 0
    while i < len(word):
        ch = word[i]
        if i + 1 < len(word) and word[i + 1] == "\u093c":
            units.append(ch + "\u093c")
            i += 2
        else:
            units.append(ch)
            i += 1

    out: list[str] = []
    n = len(units)
    for idx, u in enumerate(units):
        base = u[0]
        has_nukta = len(u) == 2 and u[1] == "\u093c"
        if u in _VOWELS:
            out.append(_VOWELS[u])
            continue
        if u in _MATRAS:
            out.append(_MATRAS[u])
            continue
        if u == "्":  # virama
            continue
        if u in ("ं", "ँ"):
            # Nasalization; use 'm' before labials, else 'n'
            nxt = units[idx + 1][0] if idx + 1 < n else ""
            out.append("m" if nxt in ("प", "फ", "ब", "भ", "म") else "n")
            continue
        if u == "ः":
            out.append("h")
            continue
        if u == "।":
            out.append(".")
            continue

        rom = _NUKTA_CONSONANTS.get((base, "\u093c")) if has_nukta else _CONSONANTS.get(base)
        if rom is None:
            out.append(u)
            continue

        out.append(rom)
        nxt = units[idx + 1] if idx + 1 < n else ""
        # Check whether inherent schwa 'a' should be emitted
        if nxt == "्" or nxt in _MATRAS:
            continue
        if nxt in ("ं", "ँ"):
            out.append("a")
            continue
        # At word end, drop inherent 'a' unless single-character word
        if idx == n - 1:
            if n == 1:
                out.append("a")
            continue
        # Medial schwa deletion: if not at start, previous didn't have halant,
        # and next is a consonant followed by a vowel/matra (not halant)
        prev = units[idx - 1] if idx > 0 else ""
        nxt2 = units[idx + 2] if idx + 2 < n else ""
        is_first_consonant = idx == 0 or (idx == 1 and prev in _VOWELS)
        nxt_is_cons = nxt[0] in _CONSONANTS
        if not is_first_consonant and prev != "्" and nxt_is_cons and (nxt2 in _MATRAS):
            continue
        out.append("a")

    return "".join(out)


def devanagari_to_hinglish(text: str) -> str:
    """Transliterate Devanagari words in `text` to conversational Roman Hinglish, leaving Latin text intact."""
    if not _DEVANAGARI_RE.search(text):
        return text
    return _DEVANAGARI_RE.sub(lambda m: _transliterate_dev_word(m.group(0)), text)


# ---------------------------------------------------------------------------
# Whisper model loading & runtime selection
# ---------------------------------------------------------------------------

def resolve_runtime(cfg: dict) -> tuple[str, str]:
    """Choose (device, compute_type) automatically or from cfg."""
    dev = str(cfg.get("device") or "auto").lower()
    ctype = str(cfg.get("compute_type") or "auto").lower()
    if dev == "auto":
        dev = "cpu"
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                dev = "cuda"
        except Exception:
            dev = "cpu"
    if ctype == "auto":
        ctype = "float16" if dev == "cuda" else "int8"
    return dev, ctype


def whisper(name: str, device: str = "cpu", compute_type: str = "int8"):
    """Cached WhisperModel keyed by (name, device, compute_type)."""
    key = (name, device, compute_type)
    with _models_lock:
        if key not in _models:
            from faster_whisper import WhisperModel
            say(f"loading Whisper '{name}' ({device}/{compute_type})...", "step")
            dl_root = model_path("whisper")
            if not dl_root.exists():
                dl_root = writable_models_dir("whisper")
            cpu_threads = min(8, max(2, os.cpu_count() or 4)) if device == "cpu" else 0
            try:
                _models[key] = WhisperModel(
                    name,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=cpu_threads,
                    num_workers=1,
                    download_root=str(dl_root),
                )
            except Exception:
                # Retry strictly offline in case Hub metadata check failed while cache is already present
                _models[key] = WhisperModel(
                    name,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=cpu_threads,
                    num_workers=1,
                    download_root=str(dl_root),
                    local_files_only=True,
                )
        return _models[key]


DOMAIN_VOCABULARIES: dict[str, list[str]] = {
    "gaming": ["clutch", "ace", "headshot", "GG", "respawn", "nerf", "buff", "stream snipe", "ranked", "lobby"],
    "valorant": ["Valorant", "Vandal", "Phantom", "Radiant", "spike", "Jett", "Omen", "clutch", "ace"],
    "gta": ["GTA", "GTA 6", "Vice City", "Lucia", "Jason", "wanted level", "heist", "RP", "Mythpat"],
    "bgmi": ["BGMI", "PUBG", "Erangel", "chicken dinner", "squad wipe", "revive", "zone", "flare gun", "headshot"],
    "freefire": ["Free Fire", "Booyah", "one tap", "gloo wall", "rush", "custom room"],
    "minecraft": ["Minecraft", "Nether", "Ender Dragon", "Creeper", "speedrun", "hardcore", "redstone"],
    "podcast": ["episode", "guest", "podcast", "subscribe", "clip", "perspective"],
    "hinglish": ["bhai", "yaar", "kya", "matlab", "accha", "scene", "bro", "OP", "arre", "pakka", "gazab", "lobby"],
    "ta": ["bro", "machan", "mass", "semma", "vera level", "clutch", "podu", "dei", "enna"],
    "tanglish": ["bro", "machan", "mass", "semma", "vera level", "clutch", "podu", "dei", "enna"],
    "mr": ["bhau", "arre", "ekdam", "kadak", "bhari", "clutch"],
    "bn": ["dada", "bhai", "darun", "oshadharon", "clutch"],
}


def build_initial_prompt(
    topic: str | None = None,
    creator: str | None = None,
    title: str | None = None,
    vocabulary: list[str] | None = None,
    language: str | None = None,
) -> str | None:
    """Build a short context prompt to boost proper nouns, game terms, and creator names."""
    parts: list[str] = []
    if topic:
        parts.append(f"Topic: {topic}.")
    if creator and creator.lower() not in ("local", "creator", "?"):
        parts.append(f"Creator: {creator}.")
    if title:
        clean_title = re.sub(r"[|#\[\]()]+", " ", title).strip()
        if clean_title:
            parts.append(f"Stream: {clean_title[:90]}.")
    merged_vocab: list[str] = []
    low_topic = (topic or "").lower()
    for key, terms in DOMAIN_VOCABULARIES.items():
        if key in low_topic or (language and key == str(language).lower()):
            merged_vocab.extend(terms)
    if vocabulary:
        merged_vocab.extend(str(v).strip() for v in vocabulary if str(v).strip())
    deduped = list(dict.fromkeys(v for v in merged_vocab if v))
    if deduped:
        parts.append("Terms: " + ", ".join(deduped[:35]) + ".")
    return " ".join(parts) if parts else None


# ---------------------------------------------------------------------------
# Word-token post-processing (contractions, hallucinations, timestamps, glossary)
# ---------------------------------------------------------------------------

def merge_word_tokens(raw_words: list[dict]) -> list[dict]:
    """Merge BPE subword fragments, contractions ('t, 's, 'm), and attached punctuation.

    Each input dict can have keys: s, e, w, raw (optional raw Whisper token with leading space), p (optional prob).
    """
    merged: list[dict] = []
    for item in raw_words:
        raw = item.get("raw")
        text = str(item.get("w", "")).strip()
        if not text:
            continue
        s = float(item["s"])
        e = max(s + 0.02, float(item["e"]))
        p = float(item.get("p", 1.0))

        attach = False
        if merged:
            prev_w = merged[-1]["w"]
            low = text.lower()
            no_leading_space = raw is not None and not str(raw).startswith((" ", "\t", "\n"))
            if no_leading_space:
                attach = True
            elif low in _CONTRACTION_PARTS or low.startswith(("'", "’")):
                attach = True
            elif _TRAILING_PUNCT_RE.match(text):
                attach = True
            elif _OPEN_PREFIX_RE.search(prev_w):
                attach = True

        if attach and merged:
            merged[-1]["w"] += text
            merged[-1]["e"] = round(max(merged[-1]["e"], e), 3)
            merged[-1]["p"] = round(min(merged[-1].get("p", 1.0), p), 3)
        else:
            merged.append({"s": round(s, 3), "e": round(e, 3), "w": text, "p": round(p, 3)})
    return merged


def _strip_phantoms(words: list[dict]) -> list[dict]:
    """Remove isolated known Whisper silence-hallucination phrases."""
    if not words:
        return words
    joined = " ".join(w["w"].lower().strip(".,!?") for w in words)
    if len(words) <= 8 and any(p in joined for p in PHANTOM_PHRASES):
        avg_p = sum(w.get("p", 1.0) for w in words) / len(words)
        if avg_p < 0.72:
            return []
    return words


def clean_words(words: list[dict], hallucination_filter: bool = True) -> list[dict]:
    """Collapse stuttering Whisper hallucination loops and enforce strict monotonic timings."""
    if not words:
        return []
    filtered = words
    if hallucination_filter:
        # 1. Collapse single-word stutters repeated >= 4 times consecutively
        deduped: list[dict] = []
        run_word = ""
        run_count = 0
        for w in filtered:
            norm = re.sub(r"[^\w']", "", w["w"].lower())
            if norm and norm == run_word:
                run_count += 1
            else:
                run_word = norm
                run_count = 1
            if run_count <= 3:
                deduped.append(dict(w))
        filtered = deduped

    # 2. Enforce strictly monotonic, non-overlapping timestamps
    out: list[dict] = []
    for w in filtered:
        text = str(w.get("w", "")).strip()
        if not text or not re.search(r"[\w\u0900-\u097f]", text):
            continue
        s = max(0.0, float(w["s"]))
        e = max(s + 0.04, float(w["e"]))
        if out and s < out[-1]["e"]:
            prev = out[-1]
            # Split overlap cleanly at midpoint if substantial, else snap start
            if prev["s"] < s:
                mid = round((prev["e"] + s) / 2, 3)
                if mid > prev["s"] + 0.02:
                    prev["e"] = mid
                    s = mid
                else:
                    s = prev["e"]
            else:
                s = prev["e"]
            e = max(s + 0.04, e)
        item = {"s": round(s, 3), "e": round(e, 3), "w": text}
        if "p" in w:
            item["p"] = round(float(w["p"]), 3)
        out.append(item)
    return out


def apply_glossary(words: list[dict], glossary: dict[str, str] | None) -> list[dict]:
    """Apply case-insensitive word/multi-word replacements while preserving timestamps."""
    if not words or not glossary:
        return words
    rules: list[tuple[list[str], list[str], list[str]]] = []
    for src, dst in glossary.items():
        raw_toks = [t.lower() for t in str(src).strip().split() if t.strip()]
        bare_toks = [re.sub(r"^[^\w']+|[^\w']+$", "", t) for t in raw_toks]
        d_toks = str(dst).strip().split()
        if raw_toks and d_toks:
            rules.append((raw_toks, bare_toks, d_toks))
    if not rules:
        return words
    # Match longest phrases first
    rules.sort(key=lambda r: -len(r[0]))

    out: list[dict] = []
    i = 0
    n = len(words)
    while i < n:
        matched = False
        for src_raw, src_bare, dst_toks in rules:
            k = len(src_raw)
            if i + k > n:
                continue
            window_raw = [words[i + j]["w"].lower() for j in range(k)]
            window_bare = [re.sub(r"^[^\w']+|[^\w']+$", "", w) for w in window_raw]
            exact_match = window_raw == src_raw
            bare_match = all(src_bare) and window_bare == src_bare
            if exact_match or bare_match:
                first_w = words[i]["w"]
                last_w = words[i + k - 1]["w"]
                lead = re.match(r"^([^\w']*)", first_w).group(1)
                trail = re.search(r"([^\w']*)$", last_w).group(1)
                s0 = float(words[i]["s"])
                e0 = float(words[i + k - 1]["e"])
                step = max(0.04, (e0 - s0) / len(dst_toks))
                for di, dw in enumerate(dst_toks):
                    add_lead = lead if (di == 0 and not exact_match and not re.match(r"^[^\w']+", dw)) else ""
                    add_trail = trail if (di == len(dst_toks) - 1 and not exact_match and not re.search(r"[^\w']+$", dw)) else ""
                    txt = add_lead + dw + add_trail
                    ws = round(s0 + di * step, 3)
                    we = round(e0 if di == len(dst_toks) - 1 else s0 + (di + 1) * step, 3)
                    out.append({"s": ws, "e": max(ws + 0.04, we), "w": txt})
                i += k
                matched = True
                break
        if not matched:
            out.append(dict(words[i]))
            i += 1
    return out


def align_corrected_text(orig_words: list[dict], edited_text: str) -> list[dict]:
    """Re-align edited transcript text onto existing word timestamps using SequenceMatcher."""
    new_tokens = [t for t in edited_text.split() if t.strip()]
    if not new_tokens:
        return []
    if not orig_words:
        return [{"s": round(i * 0.4, 3), "e": round((i + 1) * 0.4, 3), "w": t} for i, t in enumerate(new_tokens)]

    a = [re.sub(r"[^\w']", "", w["w"].lower()) or w["w"].lower() for w in orig_words]
    b = [re.sub(r"[^\w']", "", t.lower()) or t.lower() for t in new_tokens]
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    aligned: list[dict] = []

    for tag_op, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag_op == "equal":
            for oi, nj in zip(range(i1, i2), range(j1, j2)):
                aligned.append({"s": orig_words[oi]["s"], "e": orig_words[oi]["e"], "w": new_tokens[nj]})
        elif tag_op in ("replace", "insert"):
            if i2 > i1:
                t_start = orig_words[i1]["s"]
                t_end = orig_words[i2 - 1]["e"]
            else:
                prev_end = aligned[-1]["e"] if aligned else orig_words[0]["s"]
                next_start = orig_words[i1]["s"] if i1 < len(orig_words) else prev_end + 0.35 * (j2 - j1)
                t_start = prev_end
                t_end = max(prev_end + 0.1 * (j2 - j1), next_start)
            count = j2 - j1
            step = max(0.04, (t_end - t_start) / count)
            for k, nj in enumerate(range(j1, j2)):
                ws = round(t_start + k * step, 3)
                we = round(t_end if k == count - 1 else t_start + (k + 1) * step, 3)
                aligned.append({"s": ws, "e": max(ws + 0.04, we), "w": new_tokens[nj]})
    return clean_words(aligned, hallucination_filter=False)


_INTERROGATIVES = {
    "what", "why", "how", "who", "where", "when", "kya", "kaise", "kyon", "kahan", "kaun", "kab",
}


def restore_punctuation_and_casing(words: list[dict]) -> list[dict]:
    """Conservatively restore sentence capitalization and pause punctuation without altering spoken words."""
    if not words:
        return words
    out = [dict(w) for w in words]
    clause_start_idx = 0
    for i, w in enumerate(out):
        txt = str(w.get("w") or "").strip()
        if not txt:
            continue
        is_start = (i == 0) or (i > 0 and str(out[i - 1].get("w", "")).endswith((".", "!", "?")))
        if is_start:
            clause_start_idx = i
            if txt[0].islower() and txt[0].isalpha():
                txt = txt[0].upper() + txt[1:]
        gap_next = (float(out[i + 1]["s"]) - float(w["e"])) if i + 1 < len(out) else 9.0
        if gap_next >= 0.70 and not txt.endswith((".", "!", "?", ",")):
            head_tok = re.sub(r"[^\w']", "", str(out[clause_start_idx].get("w", "")).lower())
            txt += "?" if head_tok in _INTERROGATIVES else "."
        w["w"] = txt
    return out


def build_low_confidence_report(words: list[dict], threshold: float = 0.62) -> dict:
    """Summarize low-confidence transcribed tokens with neighboring context for fast human/agent review."""
    flagged: list[dict] = []
    for i, w in enumerate(words):
        conf = float(w.get("p", 1.0) or 1.0)
        if w.get("low_conf") or conf < threshold:
            ctx_words = " ".join(str(x.get("w", "")) for x in words[max(0, i - 2): min(len(words), i + 3)])
            flagged.append({
                "index": i,
                "start": round(float(w["s"]), 2),
                "end": round(float(w["e"]), 2),
                "word": w["w"],
                "confidence": round(conf, 3),
                "context": ctx_words,
            })
    return {
        "threshold": threshold,
        "total_words": len(words),
        "flagged_count": len(flagged),
        "needs_review": len(flagged) > 0,
        "items": flagged,
    }


# ---------------------------------------------------------------------------
# Transcription entry points
# ---------------------------------------------------------------------------

def _whisper_language(lang: str | None) -> tuple[str | None, bool]:
    """Map user language setting -> (whisper_lang_arg, should_romanize)."""
    if not lang or str(lang).lower() == "auto":
        return None, False
    low = str(lang).lower().strip()
    if low == "hinglish":
        # Transcribe with Hindi acoustic model so Hindi words are phonetically exact,
        # then romanize Devanagari tokens to Hinglish while preserving English words.
        return "hi", True
    return low, False


def _estimate_f0(x: np.ndarray, rate: int = RATE) -> float:
    """Fast autocorrelation fundamental pitch estimator in [70 Hz, 340 Hz]."""
    win = x[: min(len(x), rate)]
    if len(win) < rate // 10:
        return 140.0
    win = win - float(np.mean(win))
    ac = np.correlate(win, win, mode="full")[len(win) - 1:]
    lo_lag, hi_lag = max(1, rate // 340), min(len(ac) - 1, rate // 70)
    if hi_lag <= lo_lag:
        return 140.0
    lag = lo_lag + int(np.argmax(ac[lo_lag:hi_lag]))
    return float(rate / max(1, lag))


def _turn_signature(seg: np.ndarray, rate: int = RATE) -> np.ndarray | None:
    """Extract a scale-invariant acoustic speaker vector (F0 pitch + spectral tilt + ZCR)."""
    if len(seg) < int(rate * 0.25):
        return None
    x = seg.astype(np.float32)
    x = x - np.mean(x)
    rms = float(np.sqrt(np.mean(x ** 2)))
    if rms < 1e-4:
        return None
    x = x / (rms + 1e-6)
    f0_norm = (_estimate_f0(x, rate=rate) - 150.0) / 100.0
    zcr = float(np.mean(np.abs(np.diff(np.signbit(x)))))
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) + 1e-8
    freqs = np.fft.rfftfreq(len(x), d=1.0 / rate)
    mag_sum = float(np.sum(spec)) + 1e-8
    centroid = float(np.sum(freqs * spec) / mag_sum) / 2500.0
    cum = np.cumsum(spec) / mag_sum
    rolloff = float(freqs[min(len(freqs) - 1, int(np.searchsorted(cum, 0.85)))]) / 3500.0
    bands = [(80, 220), (220, 500), (500, 1200), (1200, 2800), (2800, 6500)]
    band_vals = np.array(
        [
            float(np.log10(np.mean(spec[(freqs >= f0) & (freqs < f1)] ** 2) + 1e-6))
            if np.any((freqs >= f0) & (freqs < f1))
            else -6.0
            for f0, f1 in bands
        ],
        dtype=np.float32,
    )
    band_rel = band_vals - float(np.mean(band_vals))
    vec = np.array([f0_norm * 1.4, (zcr - 0.1) * 6.0, centroid - 0.5, rolloff - 0.5, *band_rel], dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    return vec / (norm + 1e-6)


def diarize_words(
    samples: np.ndarray,
    words: list[dict],
    rate: int = RATE,
    max_speakers: int = 4,
    pause_split: float = 0.35,
) -> list[dict]:
    """Assign lightweight acoustic speaker labels ('Speaker 1', 'Speaker 2', ...) to words."""
    if not words or len(samples) < rate:
        return words

    turns: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        gap = float(w["s"]) - float(cur[-1]["e"]) if cur else 0.0
        end_sentence = bool(cur and str(cur[-1].get("w", "")).endswith((".", "!", "?")))
        if cur and (gap > pause_split or (end_sentence and gap > 0.18)):
            turns.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        turns.append(cur)

    sigs: list[np.ndarray | None] = []
    for turn in turns:
        i0 = max(0, int(float(turn[0]["s"]) * rate))
        i1 = min(len(samples), int(float(turn[-1]["e"]) * rate))
        sigs.append(_turn_signature(samples[i0:i1], rate=rate))

    valid_sigs = [s for s in sigs if s is not None]
    if not valid_sigs:
        for w in words:
            w["spk"] = "Speaker 1"
        return words

    centroids: list[np.ndarray] = [valid_sigs[0]]
    turn_labels: list[int] = []
    # Cosine similarity threshold separating distinct voices without over-splitting one voice
    sim_threshold = 0.78
    for sig in sigs:
        if sig is None:
            turn_labels.append(turn_labels[-1] if turn_labels else 1)
            continue
        sims = [float(np.dot(sig, c)) for c in centroids]
        best_idx = int(np.argmax(sims))
        if sims[best_idx] >= sim_threshold or len(centroids) >= max_speakers:
            # Update running centroid gently
            c = centroids[best_idx] * 0.8 + sig * 0.2
            centroids[best_idx] = c / (float(np.linalg.norm(c)) + 1e-6)
            turn_labels.append(best_idx + 1)
        else:
            centroids.append(sig)
            turn_labels.append(len(centroids))

    for turn, spk_num in zip(turns, turn_labels):
        label = f"Speaker {spk_num}"
        for w in turn:
            w["spk"] = label
    return words


def attach_translations(words: list[dict], tr_segments: list[dict]) -> list[dict]:
    """Attach segment-level English translations (`tr`) onto overlapping primary words."""
    if not words or not tr_segments:
        return words
    for seg in tr_segments:
        ss, se, stxt = float(seg["s"]), float(seg["e"]), str(seg["text"]).strip()
        if not stxt:
            continue
        matched = [w for w in words if float(w["e"]) > ss and float(w["s"]) < se]
        if matched:
            matched[0]["tr"] = stxt
    return words


def transcribe(
    model_name: str,
    samples: np.ndarray,
    language: str | None = None,
    offset: float = 0.0,
    cfg: dict | None = None,
    initial_prompt: str | None = None,
    task: str = "transcribe",
    is_scan: bool = False,
) -> tuple[list[dict], str]:
    """Transcribe (or translate) audio samples -> (word list [{s, e, w, p, low_conf, ...}], detected_language)."""
    cfg = cfg or {}
    device, compute_type = resolve_runtime(cfg)
    w_lang, auto_romanize = _whisper_language(language)
    romanize = (bool(cfg.get("romanize")) or auto_romanize) and task == "transcribe"
    hallucination_filter = cfg.get("hallucination_filter", True)

    np.seterr(all="ignore")
    model = whisper(model_name, device=device, compute_type=compute_type)
    proc_mode = str(cfg.get("processing_mode") or "balanced").lower()
    if model_name == "tiny" or proc_mode == "fast":
        eff_beam = 1
    elif device == "cpu" and proc_mode != "quality_first":
        eff_beam = 2
    else:
        eff_beam = 5

    def _decode_segments(lang_arg: str | None) -> tuple[list[dict], list[dict], object]:
        segs, inf = model.transcribe(
            samples,
            language=lang_arg,
            task=task,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 350, "speech_pad_ms": 180},
            beam_size=eff_beam,
            condition_on_previous_text=True,
            initial_prompt=initial_prompt,
            hallucination_silence_threshold=1.5 if hallucination_filter else None,
        )
        rw: list[dict] = []
        trs: list[dict] = []
        for seg in segs:
            no_speech = getattr(seg, "no_speech_prob", 0.0) or 0.0
            avg_logprob = getattr(seg, "avg_logprob", 0.0) or 0.0
            if hallucination_filter and no_speech > 0.78 and avg_logprob < -1.05:
                continue
            seg_text = str(getattr(seg, "text", "") or "").strip()
            if task == "translate" and seg_text:
                trs.append({"s": float(seg.start) + offset, "e": float(seg.end) + offset, "text": seg_text})
            seg_raw: list[dict] = []
            for w in seg.words or []:
                raw_txt = w.word
                stripped = raw_txt.strip()
                if not stripped:
                    continue
                prob = float(getattr(w, "probability", 1.0) or 1.0)
                seg_raw.append({
                    "s": float(w.start) + offset,
                    "e": float(w.end) + offset,
                    "w": stripped,
                    "raw": raw_txt,
                    "p": prob,
                })
            seg_merged = merge_word_tokens(seg_raw)
            if hallucination_filter:
                seg_merged = _strip_phantoms(seg_merged)
            rw.extend(seg_merged)
        return rw, trs, inf

    raw_words, tr_segments, info = _decode_segments(w_lang)
    # Code-switching safety fallback: if forced 'hi' under Hinglish misses audible English/mixed speech, retry auto-detect
    if auto_romanize and task == "transcribe" and len(samples) >= RATE:
        real_cnt = sum(1 for w in raw_words if re.search(r"[\w\u0900-\u097f]", str(w.get("w") or "")))
        min_expected = max(3, int((len(samples) / RATE) / 8.0))
        rms_lvl = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
        if real_cnt < min_expected and rms_lvl >= 0.012:
            fb_words, fb_tr, fb_info = _decode_segments(None)
            fb_real = sum(1 for w in fb_words if re.search(r"[\w\u0900-\u097f]", str(w.get("w") or "")))
            if fb_real > real_cnt:
                raw_words, tr_segments, info = fb_words, fb_tr, fb_info

    words = clean_words(raw_words, hallucination_filter=hallucination_filter)
    for w in words:
        if float(w.get("p", 1.0)) < 0.62:
            w["low_conf"] = True
    if romanize:
        for w in words:
            w["w"] = devanagari_to_hinglish(w["w"])
    words = apply_glossary(words, cfg.get("glossary"))
    words = clean_words(words, hallucination_filter=False)
    if task == "transcribe":
        words = restore_punctuation_and_casing(words)
    if cfg.get("diarize") and task == "transcribe" and offset == 0.0:
        words = diarize_words(samples, words)
    if cfg.get("dual_language") and task == "transcribe" and (getattr(info, "language", None) or w_lang) != "en":
        # Run paired English translation pass for dual-language captions
        _, _ = tr_segments, None
        tr_segs = []
        t_segs, _ = model.transcribe(
            samples,
            language=w_lang,
            task="translate",
            vad_filter=True,
            beam_size=2,
            condition_on_previous_text=True,
        )
        for ts in t_segs:
            txt = str(getattr(ts, "text", "") or "").strip()
            if txt:
                tr_segs.append({"s": float(ts.start) + offset, "e": float(ts.end) + offset, "text": txt})
        attach_translations(words, tr_segs)

    detected = getattr(info, "language", None) or (w_lang or "en")
    return words, detected


def _volume(samples: np.ndarray) -> list[float]:
    n = len(samples) // RATE
    if not n:
        return []
    sec = samples[: n * RATE].reshape(n, RATE)
    return (20 * np.log10(np.sqrt(np.mean(sec ** 2, axis=1)) + 1e-5)).round(1).tolist()


def detect_silences(
    samples: np.ndarray,
    words: list[dict],
    min_silence: float = 0.85,
    pad: float = 0.12,
    rate: int = RATE,
) -> list[tuple[float, float]]:
    """Find silent dead-air spans where BOTH no words are spoken AND audio energy is low."""
    duration = len(samples) / rate if len(samples) else 0.0
    if duration <= min_silence + 0.5:
        return []
    # Compute 50ms RMS energy envelope
    hop = max(1, rate // 20)
    n_frames = len(samples) // hop
    if not n_frames:
        return []
    rms = np.sqrt(np.mean(samples[: n_frames * hop].reshape(n_frames, hop) ** 2, axis=1))
    db = 20.0 * np.log10(rms + 1e-6)
    noise_floor = float(np.percentile(db, 20))
    thresh = min(-28.0, max(-48.0, noise_floor + 6.0))

    # Build word speech intervals padded by `pad`
    speech = []
    for w in words:
        a = max(0.0, float(w["s"]) - pad)
        b = min(duration, float(w["e"]) + pad)
        if speech and a <= speech[-1][1]:
            speech[-1] = (speech[-1][0], max(speech[-1][1], b))
        else:
            speech.append((a, b))

    # Candidate gaps between speech intervals
    gaps: list[tuple[float, float]] = []
    cursor = 0.0
    for a, b in speech:
        if a - cursor >= min_silence:
            gaps.append((cursor, a))
        cursor = max(cursor, b)
    if duration - cursor >= min_silence:
        gaps.append((cursor, duration))

    # Confirm each gap is genuinely quiet (so reactions/laughter without words aren't cut)
    silences: list[tuple[float, float]] = []
    for g0, g1 in gaps:
        i0 = max(0, int(g0 * 20))
        i1 = min(len(db), int(g1 * 20))
        if i1 <= i0:
            continue
        if float(np.percentile(db[i0:i1], 85)) <= thresh:
            silences.append((round(g0, 3), round(g1, 3)))
    return silences


def scan(
    audio_path: Path,
    total: float,
    lo: float,
    hi: float,
    work: Path,
    cfg: dict,
    live: bool = False,
    prompt_hint: str | None = None,
    on_block_done=None,
) -> dict:
    """Scan [lo, hi) in cached blocks for words, resolved language, and per-second volume."""
    if not probe(audio_path).get("has_audio", True):
        secs = max(1, int(np.ceil(total)))
        curve = np.full(secs, -60.0, dtype=np.float32)
        return {"words": [], "language": cfg.get("language") or "en", "volume": curve, "silent": True}

    size = max(1, int(round(float(cfg["block_minutes"]) * 60)))
    folder = work / "blocks"
    folder.mkdir(exist_ok=True)
    first, last = int(lo // size), int(max(lo, hi - 0.01) // size)
    language = cfg.get("language")
    scan_lang_arg = None if (not language or str(language).lower() == "auto") else language
    enhance = bool(cfg.get("speech_enhance", True))
    audio_track = int(cfg.get("audio_track", 0) or 0)
    dev_resolved, _ = resolve_runtime(cfg)
    scan_workers = 1 if dev_resolved == "cpu" else 2
    words: list[dict] = []
    volume: dict[int, float] = {}
    lang_votes: Counter[str] = Counter()
    count = last - first + 1
    say(
        f"listening to {(hi - lo) / 60:.0f} min of audio ({count} block(s) of {cfg['block_minutes']} min)...",
        "step",
    )

    def one_block(b: int):
        path = folder / f"{b:04d}.json"
        start = b * size
        length = min(size, total - start)
        if length <= 1:
            return b, None
        block = read_json(path)
        cache_ver = 2
        if (
            not block
            or block.get("v", 1) < cache_ver
            or (block.get("length", 0) + 1 < length)
            or block.get("model") != cfg["scan_model"]
            or block.get("lang_req") != (scan_lang_arg or "auto")
        ):
            raw_samples = decode(audio_path, RATE, start, length, enhance=False, audio_track=audio_track)
            tx_samples = (
                decode(audio_path, RATE, start, length, enhance=True, audio_track=audio_track)
                if enhance
                else raw_samples
            )
            got, lang = transcribe(
                cfg["scan_model"],
                tx_samples,
                scan_lang_arg,
                offset=start,
                cfg=cfg,
                initial_prompt=prompt_hint,
                is_scan=True,
            )
            block = {
                "v": cache_ver,
                "model": cfg["scan_model"],
                "lang_req": scan_lang_arg or "auto",
                "length": length,
                "words": got,
                "volume": _volume(raw_samples),
                "language": lang,
            }
            if not (live and length < size):
                write_json(path, block)
        return b, block

    results: dict[int, dict] = {}
    completed = 0
    with ThreadPoolExecutor(max_workers=scan_workers) as pool:
        for b, block in pool.map(one_block, range(first, last + 1)):
            completed += 1
            say(f"  heard {completed}/{count}", "info")
            if block:
                results[b] = block
            if on_block_done is not None:
                try:
                    on_block_done(completed, count, b)
                except Exception:
                    pass

    for b in range(first, last + 1):
        block = results.get(b)
        if not block:
            continue
        start = b * size
        block_words = [w for w in block["words"] if lo <= w["s"] < hi]
        words.extend(block_words)
        if block.get("language") and block_words:
            lang_votes[block["language"]] += len(block_words)
        for i, db in enumerate(block["volume"]):
            volume[start + i] = db

    resolved_language = scan_lang_arg or (lang_votes.most_common(1)[0][0] if lang_votes else "en")
    secs = int(np.ceil(total))
    typical = float(np.median(list(volume.values()))) if volume else -40.0
    curve = np.full(secs, typical, dtype=np.float32)
    for t, db in volume.items():
        if t < secs:
            curve[t] = db
    return {"words": words, "language": resolved_language, "volume": curve, "silent": not bool(words)}


def spikes(curve: np.ndarray, window: int = 180) -> np.ndarray:
    """Measure how many dB each second sits above the local baseline."""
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


def chat_speed(url: str, args: list[str], work: Path, meta: dict, cfg: dict) -> list[int] | None:
    """Extract YouTube live-chat message counts per 10s bucket, or None."""
    if meta.get("is_local"):
        return None
    if not cfg["chat_replay"] or "youtube" not in str(meta.get("extractor_key", "")).lower():
        return None
    if meta.get("live_status") not in ("was_live", "post_live"):
        return None
    cached = work / "chat.json"
    if cached.exists():
        return read_json(cached)
    say("reading live chat replay (tracks audience reaction spikes)...", "step")
    try:
        safe_url = validate_remote_url(url, resolve_dns=False)
        run(
            [
                "yt-dlp",
                *args,
                "--skip-download",
                "--write-subs",
                "--sub-langs",
                "live_chat",
                "-o",
                str(work / "chat"),
                "--",
                safe_url,
            ],
            timeout=cfg["chat_timeout"],
        )
    except Problem as exc:
        say(f"chat replay skipped ({str(exc)[:80]})", "warn")
    files = sorted(work.glob("chat*.live_chat.json*"))
    if not files:
        write_json(cached, None)
        return None
    counts: dict[int, int] = {}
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


# ---------------------------------------------------------------------------
# External & remote source caption parsing and validation (caption-assisted scan)
# ---------------------------------------------------------------------------

_BRACKET_NON_SPEECH_RE = re.compile(r"^\[[^\]]{1,40}\]$|^\([^\)]{1,40}\)$|^♪.*♪$")
_VTT_TS_RE = re.compile(
    r"(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})"
)
_INLINE_VTT_WORD_RE = re.compile(r"<(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})>")
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _ts_parts_to_sec(h: str | None, m: str, s: str, ms: str) -> float:
    return (int(h) if h else 0) * 3600.0 + int(m) * 60.0 + int(s) + int(ms) / 1000.0


def _infer_text_language(words: list[dict], filename: str = "", hint: str | None = None) -> str:
    if hint and str(hint).lower() not in ("auto", ""):
        h = str(hint).lower()
        return "hi" if h == "hinglish" else h
    sample = " ".join(str(w.get("w") or "") for w in words[:150])
    if any("\u0900" <= c <= "\u097f" for c in sample):
        return "hi"
    if any("\u0b80" <= c <= "\u0bff" for c in sample):
        return "ta"
    if any("\u0c00" <= c <= "\u0c7f" for c in sample):
        return "te"
    if any("\uac00" <= c <= "\ud7af" for c in sample):
        return "ko"
    m = re.search(r"\.([a-z]{2})(?:-[a-zA-Z0-9]+)?\.(?:json3|vtt|srt)$", filename.lower())
    if m:
        return m.group(1)
    return "en"


def _distribute_segment_tokens(tokens: list[str], s0: float, e0: float) -> list[dict]:
    if not tokens:
        return []
    dur = max(0.06 * len(tokens), e0 - s0)
    weights = [max(1, len(t)) for t in tokens]
    total_w = float(sum(weights))
    out: list[dict] = []
    cur = s0
    for tok, w in zip(tokens, weights):
        dt = dur * (w / total_w)
        out.append({"s": round(cur, 3), "e": round(cur + dt, 3), "w": tok, "p": 0.85})
        cur += dt
    return out


def parse_external_captions(
    path: str | Path,
    *,
    language_hint: str | None = None,
    romanize: bool = False,
    is_auto_hint: bool | None = None,
) -> dict:
    """Parse `.json3`, `.vtt`, `.srt`, or Cliptorx `.json` captions into structured word records."""
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise Problem(f"caption file not found: {p}")
    raw_text = p.read_text(encoding="utf-8-sig", errors="replace")
    ext = p.suffix.lower()
    raw_words: list[dict] = []
    non_speech_cues: list[dict] = []
    is_auto = bool(is_auto_hint) if is_auto_hint is not None else ("-orig." in p.name.lower() or ".auto." in p.name.lower())
    timing_source = "segment_interpolated"

    if ext == ".json3" or (ext == ".json" and '"wireMagic"' in raw_text[:400]):
        try:
            doc = json.loads(raw_text)
        except ValueError as exc:
            raise Problem(f"invalid json3 caption file '{p.name}': {exc}") from exc
        events = doc.get("events") or []
        has_token_offsets = False
        for idx, ev in enumerate(events):
            segs = ev.get("segs")
            if not segs or ev.get("aAppend"):
                continue
            ev_s = float(ev.get("tStartMs", 0)) / 1000.0
            ev_dur = float(ev.get("dDurationMs", 1500)) / 1000.0
            # Bound cue end at next non-append event start so rolling auto-captions don't overlap
            next_s = ev_s + ev_dur
            for j in range(idx + 1, min(idx + 5, len(events))):
                nxt_ev = events[j]
                if nxt_ev.get("segs") and not nxt_ev.get("aAppend") and "tStartMs" in nxt_ev:
                    cand_next = float(nxt_ev["tStartMs"]) / 1000.0
                    if cand_next > ev_s:
                        next_s = min(next_s, cand_next)
                        break
            ev_e = max(ev_s + 0.12, next_s)
            timed_segs: list[tuple[float, str]] = []
            for seg in segs:
                if "acAsrConf" in seg and is_auto_hint is None:
                    is_auto = True
                if "tOffsetMs" in seg:
                    has_token_offsets = True
                txt = str(seg.get("utf8") or "").replace("\n", " ").strip()
                if not txt:
                    continue
                t_off = float(seg.get("tOffsetMs", 0)) / 1000.0
                if _BRACKET_NON_SPEECH_RE.match(txt):
                    non_speech_cues.append({"s": round(ev_s + t_off, 2), "e": round(ev_e, 2), "cue": txt})
                    continue
                timed_segs.append((ev_s + t_off, txt))
            for s_idx, (seg_s, seg_txt) in enumerate(timed_segs):
                seg_e = timed_segs[s_idx + 1][0] if s_idx + 1 < len(timed_segs) else ev_e
                seg_e = max(seg_s + 0.08, min(ev_e, seg_e))
                toks = [t for t in seg_txt.split() if t and not _BRACKET_NON_SPEECH_RE.match(t)]
                raw_words.extend(_distribute_segment_tokens(toks, seg_s, seg_e))
        timing_source = "json3_token_offsets" if has_token_offsets else "segment_interpolated"
        fmt = "json3"
    elif ext == ".json":
        try:
            doc = json.loads(raw_text)
        except ValueError as exc:
            raise Problem(f"invalid JSON caption file '{p.name}': {exc}") from exc
        items = doc if isinstance(doc, list) else (doc.get("words") or [])
        if not isinstance(items, list):
            raise Problem(f"JSON caption file '{p.name}' must contain a 'words' list")
        for it in items:
            if isinstance(it, dict) and "w" in it and "s" in it and "e" in it:
                raw_words.append({
                    "s": float(it["s"]),
                    "e": float(it["e"]),
                    "w": str(it["w"]).strip(),
                    "p": float(it.get("p", 0.95)),
                })
        timing_source = "word_json"
        fmt = "json"
    elif ext in (".srt", ".vtt"):
        fmt = ext.lstrip(".")
        blocks = re.split(r"\r?\n\r?\n+", raw_text.strip())
        prev_line = ""
        for blk in blocks:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            if not lines or lines[0].upper().startswith(("WEBVTT", "KIND:", "LANGUAGE:", "NOTE")):
                continue
            ts_idx = next((i for i, ln in enumerate(lines) if _VTT_TS_RE.search(ln)), None)
            if ts_idx is None:
                continue
            m = _VTT_TS_RE.search(lines[ts_idx])
            if not m:
                continue
            c_s = _ts_parts_to_sec(m.group(1), m.group(2), m.group(3), m.group(4))
            c_e = _ts_parts_to_sec(m.group(5), m.group(6), m.group(7), m.group(8))
            if c_e - c_s < 0.04:
                continue
            text_body = " ".join(lines[ts_idx + 1:])
            if _INLINE_VTT_WORD_RE.search(text_body):
                timing_source = "vtt_inline_timestamps"
                if is_auto_hint is None:
                    is_auto = True
                parts = _INLINE_VTT_WORD_RE.split(text_body)
                # split yields: [first_text, h1, m1, s1, ms1, next_text, ...]
                stamps = [c_s]
                seg_texts = [_HTML_TAG_RE.sub("", parts[0]).strip()]
                k = 1
                while k + 4 <= len(parts):
                    stamps.append(_ts_parts_to_sec(parts[k], parts[k + 1], parts[k + 2], parts[k + 3]))
                    seg_texts.append(_HTML_TAG_RE.sub("", parts[k + 4]).strip() if k + 4 < len(parts) else "")
                    k += 5
                for si, stxt in enumerate(seg_texts):
                    if not stxt:
                        continue
                    if _BRACKET_NON_SPEECH_RE.match(stxt):
                        non_speech_cues.append({"s": round(stamps[si], 2), "e": round(c_e, 2), "cue": stxt})
                        continue
                    se = stamps[si + 1] if si + 1 < len(stamps) else c_e
                    toks = [t for t in stxt.split() if t and not _BRACKET_NON_SPEECH_RE.match(t)]
                    raw_words.extend(_distribute_segment_tokens(toks, stamps[si], max(stamps[si] + 0.06, se)))
            else:
                clean_line = _HTML_TAG_RE.sub("", text_body).strip()
                if not clean_line or clean_line == prev_line:
                    continue
                # Strip rolling prefix repeated from immediately preceding cue
                if prev_line and clean_line.startswith(prev_line + " "):
                    clean_line = clean_line[len(prev_line):].strip()
                prev_line = _HTML_TAG_RE.sub("", text_body).strip()
                if _BRACKET_NON_SPEECH_RE.match(clean_line):
                    non_speech_cues.append({"s": round(c_s, 2), "e": round(c_e, 2), "cue": clean_line})
                    continue
                toks = [t for t in clean_line.split() if t and not _BRACKET_NON_SPEECH_RE.match(t)]
                raw_words.extend(_distribute_segment_tokens(toks, c_s, max(c_s + 0.1, c_e)))
    else:
        raise Problem(f"unsupported caption file format '{p.suffix}' (use .json3, .vtt, .srt, or .json)")

    words = clean_words(raw_words, hallucination_filter=True)
    detected_lang = _infer_text_language(words, filename=p.name, hint=language_hint)
    want_roman = romanize or (str(language_hint or "").lower() == "hinglish")
    if want_roman:
        for w in words:
            w["w"] = devanagari_to_hinglish(w["w"])
    return {
        "words": words,
        "language": detected_lang,
        "is_auto": is_auto,
        "word_timing_source": timing_source,
        "non_speech_cues": non_speech_cues,
        "format": fmt,
        "source_path": str(p),
    }


def validate_caption_track(parsed: dict, total: float, lo: float, hi: float) -> dict:
    """Validate whether parsed source captions have reliable speech density and timing coverage."""
    span = max(1.0, float(hi) - float(lo))
    words = [w for w in (parsed.get("words") or []) if float(lo) <= float(w["s"]) < float(hi)]
    count = len(words)
    min_words = 3 if span < 20.0 else 8
    if count < min_words:
        return {
            "valid": False,
            "is_auto": bool(parsed.get("is_auto")),
            "usable_for_discovery": False,
            "trusted_for_final": False,
            "word_count": count,
            "wpm": 0.0,
            "coverage_ratio": 0.0,
            "reason": f"insufficient spoken words ({count} < {min_words}) in range",
        }
    covered_span = max(0.5, float(words[-1]["e"]) - float(words[0]["s"]))
    coverage_ratio = round(min(1.0, covered_span / span), 3)
    wpm = round(count / (span / 60.0), 1)
    top_freq = Counter(str(w["w"]).lower() for w in words).most_common(1)[0][1] / count
    if span >= 45.0 and coverage_ratio < 0.20:
        return {
            "valid": False,
            "is_auto": bool(parsed.get("is_auto")),
            "usable_for_discovery": False,
            "trusted_for_final": False,
            "word_count": count,
            "wpm": wpm,
            "coverage_ratio": coverage_ratio,
            "reason": f"caption coverage ratio too low ({coverage_ratio:.2f} < 0.20)",
        }
    if span >= 30.0 and wpm < 8.0:
        return {
            "valid": False,
            "is_auto": bool(parsed.get("is_auto")),
            "usable_for_discovery": False,
            "trusted_for_final": False,
            "word_count": count,
            "wpm": wpm,
            "coverage_ratio": coverage_ratio,
            "reason": f"speech density too sparse ({wpm:.1f} WPM < 8.0 WPM)",
        }
    if count >= 12 and top_freq > 0.75:
        return {
            "valid": False,
            "is_auto": bool(parsed.get("is_auto")),
            "usable_for_discovery": False,
            "trusted_for_final": False,
            "word_count": count,
            "wpm": wpm,
            "coverage_ratio": coverage_ratio,
            "reason": "repetitive or corrupted caption tokens detected",
        }
    is_auto = bool(parsed.get("is_auto"))
    return {
        "valid": True,
        "is_auto": is_auto,
        "usable_for_discovery": True,
        "trusted_for_final": not is_auto and parsed.get("word_timing_source") in ("word_json", "json3_token_offsets", "vtt_inline_timestamps"),
        "word_count": count,
        "wpm": wpm,
        "coverage_ratio": coverage_ratio,
        "language": parsed.get("language") or "en",
        "word_timing_source": parsed.get("word_timing_source"),
        "reason": "validated",
    }


def heard_from_captions(
    parsed: dict,
    total: float,
    lo: float,
    hi: float,
    audio_path: Path | None = None,
    audio_track: int = 0,
) -> dict:
    """Build a `heard` scan structure from validated captions (+ real audio volume if available)."""
    words = [dict(w) for w in (parsed.get("words") or []) if float(lo) <= float(w["s"]) < float(hi)]
    secs = max(1, int(np.ceil(max(float(total), float(hi), 1.0))))
    curve = np.full(secs, -36.0, dtype=np.float32)
    if audio_path is not None and Path(audio_path).is_file():
        try:
            s0 = max(0.0, float(lo))
            dur = max(1.0, min(float(total), float(hi)) - s0)
            raw = decode(audio_path, RATE, s0, dur, enhance=False, audio_track=audio_track)
            vols = _volume(raw)
            base_idx = int(s0)
            for idx, db_val in enumerate(vols):
                if base_idx + idx < secs:
                    curve[base_idx + idx] = db_val
        except Exception:
            pass
    else:
        # Mark audience reaction cues ([हंसी], [Laughter], [Applause]) so highlight picking sees laughter peaks
        for cue in parsed.get("non_speech_cues") or []:
            cs, ce = int(max(0.0, float(cue["s"]))), int(min(secs, np.ceil(float(cue["e"])) + 1))
            cue_low = str(cue.get("cue") or "").lower()
            if any(k in cue_low for k in ("हंसी", "laugh", "applause", "ताली", "cheer")):
                curve[cs:max(cs + 1, ce)] = -26.0
    return {
        "words": words,
        "language": parsed.get("language") or "en",
        "volume": curve,
        "silent": not bool(words),
        "caption_assisted": True,
        "is_auto_captions": bool(parsed.get("is_auto")),
        "word_timing_source": parsed.get("word_timing_source"),
    }
