"""Word-by-word and styled captions (.ass, .srt, .vtt, editable .captions.json).

Fixes common ASS subtitle issues:
  - Prevents overlapping Dialogue lines (eliminates double-rendered flicker)
  - Measures text width and auto-wraps with explicit \\N so captions stay inside frame
  - Supports multiple modern presets: hormozi, karaoke, pill, minimal, mrbeast, none
  - Keeps safe margins for TikTok/Reels/Shorts mobile UI overlays
"""

from __future__ import annotations

from pathlib import Path

from .common import font_family_for_ass, font_file, write_json

BREATH = 1.0  # Gaps shorter than this keep the phrase on screen

STYLE_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,{font},{size},{fill},{fill},{outline_color},{back_color},{bold},0,0,0,100,100,{spacing},0,1,{outline},{shadow},5,60,60,0,1
Style: Box,{font},{size},{box_color},{box_color},{box_color},&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _colour(hex6: str, alpha_hex: str = "00") -> str:
    h = str(hex6 or "FFFFFF").lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    return f"&H{alpha_hex.upper()}{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _t_ass(sec: float) -> str:
    sec = max(0.0, float(sec))
    cs = int(round(sec * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _t_srt(sec: float) -> str:
    sec = max(0.0, float(sec))
    ms = int(round(sec * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _t_vtt(sec: float) -> str:
    sec = max(0.0, float(sec))
    ms = int(round(sec * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def _clean_word(word: str) -> str:
    return str(word).replace("{", "").replace("}", "").replace("\\", "").strip()


def select_script_font(words: list[dict], default_font: str) -> str:
    """Choose a Unicode-capable font when captions contain complex scripts (Devanagari, Tamil, etc.)."""
    import sys

    sample = " ".join(str(w.get("w") or "") for w in words[:80])
    has_devanagari = any("\u0900" <= ch <= "\u097f" for ch in sample)
    has_tamil = any("\u0b80" <= ch <= "\u0bff" for ch in sample)
    has_indic = has_devanagari or has_tamil or any("\u0980" <= ch <= "\u0d7f" for ch in sample)
    if not has_indic:
        return default_font
    if sys.platform == "win32":
        return "Nirmala UI"
    if has_devanagari:
        return "Noto Sans Devanagari"
    if has_tamil:
        return "Noto Sans Tamil"
    return "Noto Sans"


def _measure_px(text: str, font_size: int, font_path: str | None) -> float:
    """Measure pixel width of a line using Pillow when font is available, else estimate."""
    if font_path:
        try:
            from PIL import ImageFont
            fnt = ImageFont.truetype(font_path, font_size)
            return float(fnt.getlength(text))
        except Exception:
            pass
    # Conservative monospace-weighted estimate for bold uppercase/mixed sans
    return sum(0.68 * font_size if ch.isupper() else 0.54 * font_size for ch in text)


def _wrap_indices(texts: list[str], max_px: float, font_size: int, font_path: str | None) -> list[list[int]]:
    """Split a list of display word strings into 1-2 balanced lines that fit inside `max_px`."""
    if not texts:
        return []
    full = " ".join(texts)
    if _measure_px(full, font_size, font_path) <= max_px or len(texts) == 1:
        return [list(range(len(texts)))]

    lines: list[list[int]] = []
    cur: list[int] = []
    for idx, tok in enumerate(texts):
        cand = " ".join(texts[i] for i in [*cur, idx])
        if cur and _measure_px(cand, font_size, font_path) > max_px:
            lines.append(cur)
            cur = [idx]
        else:
            cur.append(idx)
    if cur:
        lines.append(cur)
    return lines


def _pill_ass_path(w: int, h: int, r: int = 22) -> str:
    """ASS vector drawing command for a centered rounded rectangle of size (w x h)."""
    r = min(r, w // 2, h // 2)
    return (
        f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} "
        f"l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} "
        f"l {r} {h} b 0 {h} 0 {h} 0 {h - r} "
        f"l 0 {r} b 0 0 0 0 {r} 0"
    )


def phrases(words: list[dict], size: int = 3, max_chars: int = 24) -> list[list[dict]]:
    """Group word dicts into natural readable phrases without overflowing line budget."""
    out: list[list[dict]] = []
    cur: list[dict] = []
    cur_chars = 0
    for i, w in enumerate(words):
        txt = _clean_word(w["w"])
        if not txt:
            continue
        cur.append(w)
        cur_chars += len(txt) + (1 if cur_chars else 0)
        nxt = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9.0
        punct = txt.endswith((".", "!", "?")) or (txt.endswith(",") and len(cur) >= 2)
        next_len = len(_clean_word(words[i + 1]["w"])) + 1 if i + 1 < len(words) else 0
        over_chars = cur_chars + next_len > max_chars and len(cur) >= 1
        if len(cur) >= size or over_chars or nxt > 0.6 or (punct and (len(cur) >= 2 or nxt > 0.25)):
            out.append(cur)
            cur = []
            cur_chars = 0
    if cur:
        out.append(cur)
    return out


def _preset_style(preset: str, cfg: dict) -> dict:
    """Return styling parameters for a caption preset."""
    size = int(cfg["cap_size"])
    upper = bool(cfg["cap_upper"])
    outline = int(cfg["cap_outline"])
    shadow = 2
    spacing = 1
    bold = -1
    outline_color = "&H00000000"
    back_color = "&H80000000"
    cap_y = float(cfg["cap_y"])

    if preset == "minimal" or preset == "cinematic":
        upper = False
        size = max(54, int(size * (0.76 if preset == "cinematic" else 0.82)))
        outline = max(2, outline // 2)
        shadow = 2 if preset == "minimal" else 3
        spacing = 2 if preset == "cinematic" else 1
        bold = 0
        back_color = "&H66000000"
        cap_y = max(cap_y, 0.76)
    elif preset == "mrbeast":
        upper = True
        size = int(size * 1.08)
        outline = max(8, outline + 2)
        shadow = 5
    elif preset == "pill":
        upper = bool(cfg["cap_upper"])
        size = max(54, int(size * 0.88))
        outline = max(2, outline // 2)
        shadow = 0
    elif preset == "hormozi":
        upper = True
        outline = max(6, outline)
        shadow = 3

    # Keep captions inside safe vertical zone for mobile UI overlays
    cap_y = min(max(0.15, cap_y), 0.82)
    return {
        "size": size,
        "upper": upper,
        "outline": outline,
        "shadow": shadow,
        "spacing": spacing,
        "bold": bold,
        "outline_color": outline_color,
        "back_color": back_color,
        "cap_y": cap_y,
    }


def _non_overlapping_events(raw_events: list[dict]) -> list[dict]:
    """Ensure consecutive timed caption steps never overlap in libass."""
    if not raw_events:
        return []
    ordered = sorted(raw_events, key=lambda ev: (ev["start"], ev["end"]))
    clean: list[dict] = []
    for i, ev in enumerate(ordered):
        s = max(0.0, float(ev["start"]))
        e = float(ev["end"])
        if clean and s < clean[-1]["end"]:
            s = clean[-1]["end"]
        if i + 1 < len(ordered):
            nxt_s = max(s, float(ordered[i + 1]["start"]))
            if e > nxt_s:
                e = nxt_s
        if e - s < 0.03:
            # Extend previous event if this sliver got squeezed out
            if clean:
                clean[-1]["end"] = max(clean[-1]["end"], e)
            continue
        clean.append({**ev, "start": round(s, 3), "end": round(e, 3)})
    return clean


SPEAKER_PALETTE = ("FFD400", "00E5FF", "FF6B9D", "7CFF6B")


def _speaker_colour(spk: str | None, fallback_ass: str) -> str:
    if not spk:
        return fallback_ass
    digits = "".join(c for c in str(spk) if c.isdigit())
    idx = (int(digits) - 1) if digits else 0
    return _colour(SPEAKER_PALETTE[idx % len(SPEAKER_PALETTE)])


def resolve_safe_cap_y(
    desired_cap_y: float,
    W: int,
    H: int,
    avoid_rects: list[tuple[float, float, float, float]] | None = None,
) -> float:
    """Shift caption vertical anchor `desired_cap_y` away from detected faces, HUDs, or watermarks."""
    y0 = min(max(0.16, float(desired_cap_y)), 0.82)
    rects = avoid_rects or []
    if not rects:
        return y0

    band_h = max(90.0, H * 0.075)
    cap_x0, cap_x1 = W * 0.12, W * 0.88

    def _overlaps(anchor_y: float) -> float:
        cy = anchor_y * H
        cy0, cy1 = cy - band_h, cy + band_h
        pen = 0.0
        for rx, ry, rw, rh in rects:
            ox = max(0.0, min(cap_x1, rx + rw) - max(cap_x0, rx))
            oy = max(0.0, min(cy1, ry + rh) - max(cy0, ry))
            if ox > W * 0.12 and oy > 0:
                pen += ox * oy
        return pen

    if _overlaps(y0) == 0.0:
        return y0
    candidates = [y0, 0.74, 0.76, 0.78, 0.72, 0.64, 0.54, 0.82, 0.30, 0.22]
    best = min(candidates, key=lambda c: (_overlaps(c), abs(c - y0)))
    return round(best, 3)


def write(words: list[dict], length: float, path: Path, cfg: dict) -> Path | None:
    """Render word list to `.ass` at `path` (or return None if cap_preset == 'none')."""
    preset = str(cfg.get("cap_preset") or "hormozi").lower()
    if preset == "none":
        return None
    path.parent.mkdir(parents=True, exist_ok=True)

    st = _preset_style(preset, cfg)
    if cfg.get("_safe_cap_y") is not None:
        st["cap_y"] = min(max(0.16, float(cfg["_safe_cap_y"])), 0.82)
    fill = _colour(cfg["cap_color"])
    active = _colour(cfg["cap_active"])
    secondary = _colour(cfg.get("cap_secondary", "00E5FF"))
    box_col = _colour(cfg.get("cap_box_color", "111111"), "38")
    kw_set = {str(k).strip().lower() for k in (cfg.get("highlight_keywords") or []) if str(k).strip()}
    use_spk_colors = bool(cfg.get("speaker_colors"))
    use_dual = bool(cfg.get("dual_language"))

    font_name = select_script_font(words, font_family_for_ass(cfg.get("cap_font")))
    font_path = font_file("bold")

    w_px, h_px = int(cfg["width"]), int(cfg["height"])
    x = w_px // 2
    y = int(h_px * st["cap_y"])
    # Account for ~16% max pop scaling so lines never touch screen edges
    max_line_px = int(w_px * 0.78)

    header = STYLE_HEADER.format(
        w=w_px,
        h=h_px,
        font=font_name,
        size=st["size"],
        fill=fill,
        outline_color=st["outline_color"],
        back_color=st["back_color"],
        bold=st["bold"],
        spacing=0 if font_name != font_family_for_ass(cfg.get("cap_font")) else st["spacing"],
        outline=st["outline"],
        shadow=st["shadow"],
        box_color=box_col,
    )

    valid_words = [
        {
            "s": max(0.0, float(w["s"])),
            "e": min(length, max(float(w["s"]) + 0.04, float(w["e"]))),
            "w": _clean_word(w["w"]),
            "spk": w.get("spk"),
            "tr": w.get("tr"),
        }
        for w in words
        if float(w["e"]) > 0 and float(w["s"]) < length and _clean_word(w["w"])
    ]
    groups = phrases(valid_words, int(cfg["cap_words"]), int(cfg.get("cap_max_chars", 24)))

    raw_events: list[dict] = []
    for gi, group in enumerate(groups):
        texts = [_clean_word(w["w"]) for w in group]
        if st["upper"]:
            texts = [t.upper() for t in texts]
        wrapped = _wrap_indices(texts, max_line_px, st["size"], font_path)
        hard_stop = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else length
        tr_text = next((_clean_word(w["tr"]) for w in group if w.get("tr")), None) if use_dual else None

        for wi, w in enumerate(group):
            start = max(0.0, w["s"])
            if wi + 1 < len(group):
                end = group[wi + 1]["s"]
            elif hard_stop - w["e"] < BREATH:
                end = hard_stop
            else:
                end = w["e"] + 0.35
            end = min(max(end, start + 0.05), length)

            if use_spk_colors and w.get("spk"):
                active_col = _speaker_colour(w["spk"], active)
            elif preset == "mrbeast" and (gi + wi) % 2 == 1:
                active_col = secondary
            else:
                active_col = active
            raw_events.append({
                "start": start,
                "end": end,
                "texts": texts,
                "wrapped": wrapped,
                "wi": wi,
                "active_col": active_col,
                "tr_text": tr_text,
            })

    events = _non_overlapping_events(raw_events)
    rows = [header]
    for ev in events:
        texts = ev["texts"]
        wrapped = ev["wrapped"]
        wi = ev["wi"]
        acol = ev["active_col"]

        line_strs: list[str] = []
        measured_widths: list[float] = []
        for line_idxs in wrapped:
            parts: list[str] = []
            measured_widths.append(_measure_px(" ".join(texts[j] for j in line_idxs), st["size"], font_path))
            for j in line_idxs:
                t = texts[j]
                is_kw = t.lower().strip(".,!?") in kw_set
                if j == wi:
                    if preset == "hormozi":
                        parts.append(
                            f"{{\\c{acol}&\\fscx116\\fscy116\\t(0,75,\\fscx107\\fscy107)}}"
                            f"{t}{{\\c{fill}&\\fscx100\\fscy100}}"
                        )
                    elif preset == "mrbeast":
                        parts.append(
                            f"{{\\c{acol}&\\fscx120\\fscy120\\t(0,90,\\fscx109\\fscy109)}}"
                            f"{t}{{\\c{fill}&\\fscx100\\fscy100}}"
                        )
                    elif preset in ("minimal", "cinematic"):
                        parts.append(f"{{\\c{acol}&}}{t}{{\\c{fill}&}}")
                    elif preset == "pill":
                        parts.append(f"{{\\c{acol}&\\fscx106\\fscy106}}{t}{{\\c{fill}&\\fscx100\\fscy100}}")
                    else:  # karaoke
                        parts.append(f"{{\\c{acol}&\\fscx110\\fscy110}}{t}{{\\c{fill}&\\fscx100\\fscy100}}")
                elif is_kw:
                    parts.append(f"{{\\c{secondary}&}}{t}{{\\c{fill}&}}")
                else:
                    parts.append(t)
            line_strs.append(" ".join(parts))

        body = "\\N".join(line_strs)
        if ev.get("tr_text"):
            sub_sz = max(28, int(st["size"] * 0.56))
            body += f"\\N{{\\fs{sub_sz}\\c&H00DDDDDD&}}{ev['tr_text']}{{\\fs{st['size']}\\c{fill}&}}"
        if preset == "pill":
            pad_x = int(st["size"] * 0.65)
            pad_y = int(st["size"] * 0.34)
            box_w = int(max(measured_widths or [100]) + 2 * pad_x)
            box_h = int(len(wrapped) * st["size"] * 1.18 + 2 * pad_y)
            draw_cmd = _pill_ass_path(box_w, box_h, r=max(16, st["size"] // 3))
            rows.append(
                f"Dialogue: 0,{_t_ass(ev['start'])},{_t_ass(ev['end'])},Box,,0,0,0,,"
                f"{{\\an5\\pos({x},{y})\\p1}}{draw_cmd}{{\\p0}}"
            )
            rows.append(
                f"Dialogue: 1,{_t_ass(ev['start'])},{_t_ass(ev['end'])},Word,,0,0,0,,"
                f"{{\\an5\\pos({x},{y})}}{body}"
            )
        else:
            rows.append(
                f"Dialogue: 0,{_t_ass(ev['start'])},{_t_ass(ev['end'])},Word,,0,0,0,,"
                f"{{\\an5\\pos({x},{y})}}{body}"
            )

    path.write_text("\n".join(rows) + "\n", encoding="utf-8-sig")
    return path


def write_srt(words: list[dict], length: float, path: Path, cfg: dict) -> Path:
    """Export standard SRT subtitle file grouped cleanly by phrase."""
    valid = [
        {"s": max(0.0, float(w["s"])), "e": min(length, float(w["e"])), "w": _clean_word(w["w"])}
        for w in words
        if float(w["e"]) > 0 and float(w["s"]) < length and _clean_word(w["w"])
    ]
    groups = phrases(valid, int(cfg.get("cap_words", 4)), int(cfg.get("cap_max_chars", 28)))
    blocks: list[str] = []
    for idx, grp in enumerate(groups, 1):
        s = grp[0]["s"]
        e = min(length, grp[-1]["e"] + 0.15)
        if idx < len(groups):
            e = min(e, groups[idx][0]["s"])
        e = max(s + 0.05, e)
        line = " ".join(_clean_word(w["w"]) for w in grp)
        blocks.append(f"{idx}\n{_t_srt(s)} --> {_t_srt(e)}\n{line}\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


def write_vtt(words: list[dict], length: float, path: Path, cfg: dict) -> Path:
    """Export WebVTT subtitle file grouped cleanly by phrase."""
    valid = [
        {"s": max(0.0, float(w["s"])), "e": min(length, float(w["e"])), "w": _clean_word(w["w"])}
        for w in words
        if float(w["e"]) > 0 and float(w["s"]) < length and _clean_word(w["w"])
    ]
    groups = phrases(valid, int(cfg.get("cap_words", 4)), int(cfg.get("cap_max_chars", 28)))
    lines = ["WEBVTT", ""]
    for idx, grp in enumerate(groups, 1):
        s = grp[0]["s"]
        e = min(length, grp[-1]["e"] + 0.15)
        if idx < len(groups):
            e = min(e, groups[idx][0]["s"])
        e = max(s + 0.05, e)
        text = " ".join(_clean_word(w["w"]) for w in grp)
        lines.extend([f"{_t_vtt(s)} --> {_t_vtt(e)}", text, ""])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def save_captions_json(
    words: list[dict],
    path: Path,
    meta: dict | None = None,
) -> Path:
    """Persist editable word-level captions JSON for Studio re-rendering."""
    cleaned_words = []
    for w in words:
        if not str(w.get("w", "")).strip():
            continue
        item = {
            "s": round(float(w["s"]), 3),
            "e": round(float(w["e"]), 3),
            "w": str(w["w"]),
        }
        for extra_k in ("spk", "tr", "low_conf", "p"):
            if extra_k in w and w[extra_k] is not None:
                item[extra_k] = w[extra_k]
        cleaned_words.append(item)
    payload = {
        "words": cleaned_words,
        "meta": meta or {},
    }
    return write_json(path, payload)
