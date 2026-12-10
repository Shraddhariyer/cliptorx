"""Title bar styles and channel watermark PNG rendering via Pillow."""

from __future__ import annotations

import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .common import font_file


def _is_emoji(ch: str) -> bool:
    cp = ord(ch)
    return (
        0x1F000 <= cp <= 0x1FAFF
        or 0x2600 <= cp <= 0x27BF
        or 0x2B00 <= cp <= 0x2BFF
        or cp in (0x200D, 0xFE0F, 0x20E3)
    )


def _hex(c: str, alpha: int = 255) -> tuple[int, int, int, int]:
    c = str(c).lstrip("#")
    if len(c) != 6:
        c = "FFFFFF"
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)


class _Emoji:
    """Render single colour emoji using system emoji font when supported."""

    def __init__(self):
        self.path = font_file("emoji")
        self.font = None
        self.native = None
        if not self.path:
            return
        for size in (109, 136, 160, 96, 64):
            try:
                self.font = ImageFont.truetype(self.path, size)
                self.native = size
                break
            except OSError:
                continue
        if self.font and self._render("\U0001F600", 64) is None:
            self.font = None

    def draw(self, ch: str, px: int):
        return self._render(ch, px) if self.font else None

    def _render(self, ch: str, px: int):
        try:
            tile = Image.new("RGBA", (self.native * 2, self.native * 2), (0, 0, 0, 0))
            ImageDraw.Draw(tile).text(
                (self.native // 4, self.native // 4), ch, font=self.font, embedded_color=True
            )
            box = tile.getbbox()
            if not box:
                return None
            glyph = tile.crop(box)
            if ch == "\U0001F600":
                px_ = np.asarray(glyph).reshape(-1, 4).astype(np.int16)
                solid = px_[px_[:, 3] > 128, :3]
                if not len(solid) or float(np.abs(solid - solid.mean(axis=1, keepdims=True)).mean()) < 6:
                    return None
            ratio = px / max(glyph.size)
            return glyph.resize(
                (max(1, int(glyph.width * ratio)), max(1, int(glyph.height * ratio))),
                Image.LANCZOS,
            )
        except (OSError, ValueError):
            return None


def _tokens(text: str) -> list[list[tuple[str, str]]]:
    out = []
    for word in text.split():
        pieces, buf = [], ""
        for ch in word:
            if _is_emoji(ch):
                if buf:
                    pieces.append(("t", buf))
                    buf = ""
                if ch not in ("\u200d", "\ufe0f"):
                    pieces.append(("e", ch))
            elif unicodedata.category(ch) != "Cf":
                buf += ch
        if buf:
            pieces.append(("t", buf))
        if pieces:
            out.append(pieces)
    return out


def render(
    text: str,
    cfg: dict,
    path: Path,
    scale: float = 1.0,
    max_width: int | None = None,
) -> tuple[Path, int, int] | None:
    """Render the title card PNG according to `title_style` (pill/dark/accent/none)."""
    style = str(cfg.get("title_style") or "pill").lower()
    if style == "none" or not text or not text.strip():
        return None

    size = max(22, int(int(cfg["title_size"]) * min(1.2, max(0.55, float(scale or 1.0)))))
    font_path = font_file("bold", cfg.get("title_font_file"))
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    emoji = _Emoji()
    em = int(size * 1.1)
    glyphs: dict[str, object] = {}

    def piece_width(kind: str, value: str) -> float:
        if kind == "t":
            return float(font.getlength(value))
        if value not in glyphs:
            glyphs[value] = emoji.draw(value, em)
        return float(em) if glyphs[value] is not None else 0.0

    words = _tokens(text)
    space = float(font.getlength(" "))
    pad_x, pad_y, line_h = int(size * 0.6), int(size * 0.38), int(size * 1.28)
    limit = (
        max(180, int(max_width) - 2 * pad_x)
        if max_width is not None
        else int(cfg["width"]) - 2 * int(int(cfg["width"]) * 0.11) - 2 * pad_x
    )
    lines, cur, cur_w = [], [], 0.0
    for word in words:
        w = sum(piece_width(k, v) for k, v in word)
        if not w:
            continue
        extra = w + (space if cur else 0)
        if cur and cur_w + extra > limit:
            lines.append((cur, cur_w))
            cur, cur_w = [word], w
        else:
            cur.append(word)
            cur_w += extra
    if cur:
        lines.append((cur, cur_w))
    if not lines:
        raise ValueError("empty title")

    if style == "dark":
        bg = _hex("141418", 242)
        ink = _hex("FFFFFF")
        border = _hex("3A3A44", 220)
    elif style == "accent":
        bg = _hex(cfg.get("title_accent", "FFD400"))
        ink = _hex("111111")
        border = None
    else:  # pill
        bg = _hex(cfg["title_bg"])
        ink = _hex(cfg["title_fg"])
        border = None

    box_w = int(max(w for _, w in lines) + 2 * pad_x)
    box_h = int(len(lines) * line_h + 2 * pad_y)
    img = Image.new("RGBA", (box_w + 12, box_h + 12), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    radius = int(size * 0.32)
    draw.rounded_rectangle((8, 10, box_w + 8, box_h + 10), radius=radius, fill=(0, 0, 0, 80))
    draw.rounded_rectangle(
        (0, 0, box_w, box_h),
        radius=radius,
        fill=bg,
        outline=border,
        width=2 if border else 0,
    )
    ascent = font.getmetrics()[0]
    for row, (line, width) in enumerate(lines):
        x = (box_w - width) / 2
        top = pad_y + row * line_h
        baseline = top + (line_h + ascent) / 2 - size * 0.14
        for wi, word in enumerate(line):
            if wi:
                x += space
            for kind, value in word:
                if kind == "t":
                    draw.text((x, baseline), value, font=font, fill=ink, anchor="ls")
                    x += float(font.getlength(value))
                elif glyphs.get(value) is not None:
                    g = glyphs[value]
                    img.alpha_composite(g, (int(x), int(top + (line_h - g.height) / 2)))
                    x += em
    img.save(path)
    return path, img.width, img.height


def render_watermark(text: str, cfg: dict, path: Path) -> tuple[Path, int, int] | None:
    """Render a clean semi-transparent channel handle watermark PNG."""
    if not text or not str(text).strip():
        return None
    label = str(text).strip()
    size = max(24, int(cfg["width"] * 0.032))
    font_path = font_file("bold") or font_file("sans")
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    alpha = int(min(1.0, max(0.1, float(cfg.get("watermark_opacity", 0.65)))) * 255)
    tw = int(font.getlength(label)) + 28
    th = int(size * 1.65)
    img = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, tw - 1, th - 1), radius=th // 2, fill=(0, 0, 0, int(alpha * 0.55)))
    draw.text((14, th // 2), label, font=font, fill=(255, 255, 255, alpha), anchor="lm")
    img.save(path)
    return path, img.width, img.height
