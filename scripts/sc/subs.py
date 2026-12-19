"""Word-by-word captions as an ASS subtitle file (burned in by ffmpeg/libass).

Words are shown a few at a time; the word being spoken is coloured and slightly larger.
A phrase stays on screen through short breaths so captions never flicker."""

import os
import sys
import unicodedata

STYLE = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, \
Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, \
Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,{font},{size},{fill},{fill},&H00000000,&H80000000,-1,0,0,0,100,100,{spacing},0,1,\
{outline},2,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

BREATH = 1.0      # gaps shorter than this keep the phrase up


def _colour(hex6):
    h = hex6.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}".upper()


def _t(sec):
    sec = max(0.0, sec)
    cs = int(round(sec * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _clean(word):
    return unicodedata.normalize("NFC", word).replace("{", "").replace("}", "").replace("\\", "").strip()


def _detect_script(words):
    counts = {"deva": 0, "tamil": 0, "telugu": 0, "hangul": 0}
    for w in words:
        for ch in w.get("w", ""):
            o = ord(ch)
            if 0x0900 <= o <= 0x097F:
                counts["deva"] += 1
            elif 0x0B80 <= o <= 0x0BFF:
                counts["tamil"] += 1
            elif 0x0C00 <= o <= 0x0C7F:
                counts["telugu"] += 1
            elif 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF:
                counts["hangul"] += 1
    top_k, top_v = max(counts.items(), key=lambda kv: kv[1])
    return top_k if top_v > 0 else "latin"


def _script_font_and_spacing(words, cfg):
    script = _detect_script(words)
    font = cfg["cap_font"]
    spacing = 1
    if script != "latin":
        spacing = 0  # Keep 0 spacing so libass/HarfBuzz preserves Indic/Hangul ligatures
        if font == "Arial Black":
            if os.name == "nt":
                font = "Malgun Gothic" if script == "hangul" else "Nirmala UI"
            elif sys.platform == "darwin":
                font = {
                    "deva": "Kohinoor Devanagari",
                    "tamil": "Tamil Sangam MN",
                    "telugu": "Telugu Sangam MN",
                    "hangul": "Apple SD Gothic Neo",
                }[script]
            else:
                font = {
                    "deva": "Noto Sans Devanagari",
                    "tamil": "Noto Sans Tamil",
                    "telugu": "Noto Sans Telugu",
                    "hangul": "Noto Sans CJK KR",
                }[script]
    return font, spacing, script


def phrases(words, size, max_chars=28):
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 9
        punct = w["w"].endswith((".", "!", "?", "।", "॥", "。", "！", "？")) or (
            w["w"].endswith(",") and len(cur) >= 2
        )
        cur_chars = sum(len(_clean(x["w"])) for x in cur) + max(0, len(cur) - 1)
        next_len = len(_clean(words[i + 1]["w"])) + 1 if i + 1 < len(words) else 0
        if len(cur) >= size or cur_chars + next_len > max_chars or nxt > 0.6 or (punct and (len(cur) >= 2 or nxt > 0.25)):
            out.append(cur)
            cur = []
    if cur:
        if (
            len(cur) == 1
            and out
            and len(out[-1]) <= size
            and (cur[0]["s"] - out[-1][-1]["e"]) <= 0.40
            and sum(len(_clean(x["w"])) + 1 for x in out[-1]) + len(_clean(cur[0]["w"])) <= max_chars
        ):
            out[-1].append(cur[0])
        else:
            out.append(cur)
    return out


def write(words, length, path, cfg):
    """`words` are in clip time (0 = first frame). Writes `path`, returns it."""
    words = [w for w in words if w["e"] > 0 and w["s"] < length and _clean(w["w"])]
    fill, active = _colour(cfg["cap_color"]), _colour(cfg["cap_active"])
    font, spacing, script = _script_font_and_spacing(words, cfg)
    base_size = int(cfg["cap_size"])
    x, y = cfg["width"] // 2, int(cfg["height"] * cfg["cap_y"])
    rows = [STYLE.format(w=cfg["width"], h=cfg["height"], font=font,
                         size=base_size, fill=fill, outline=cfg["cap_outline"], spacing=spacing)]
    groups = phrases(words, cfg["cap_words"])
    for gi, group in enumerate(groups):
        texts = [_clean(w["w"]) for w in group]
        if cfg["cap_upper"] and script == "latin":
            texts = [t.upper() for t in texts]
        total_chars = sum(len(t) for t in texts) + max(0, len(texts) - 1)
        fs_tag = f"\\fs{max(54, int(base_size * 22 / total_chars))}" if total_chars > 22 else ""
        hard_stop = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else length
        prev_end = 0.0
        for wi, w in enumerate(group):
            start = max(prev_end, max(0.0, w["s"]))
            if wi + 1 < len(group):
                end = max(start + 0.06, group[wi + 1]["s"])
            elif hard_stop - w["e"] < BREATH:
                end = hard_stop
            else:
                end = w["e"] + 0.35
            end = min(max(end, start + 0.06), length)
            prev_end = end
            parts = []
            for j, text in enumerate(texts):
                if j == wi:
                    parts.append(f"{{\\c{active}&\\fscx110\\fscy110}}{text}{{\\c{fill}&\\fscx100\\fscy100}}")
                else:
                    parts.append(text)
            rows.append(f"Dialogue: 0,{_t(start)},{_t(end)},Word,,0,0,0,,"
                        f"{{\\pos({x},{y}){fs_tag}}}" + " ".join(parts))
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path
