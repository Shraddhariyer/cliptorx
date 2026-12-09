"""Creator brand kits, multi-handle social watermarks, logos, CTA cards, and collision avoidance."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from . import common
from .common import DATA_DIR, font_file, read_json, write_json

_DEFAULT_DATA_DIR = DATA_DIR


def brand_kits_dir(data_dir: Path | None = None) -> Path:
    base = data_dir or (DATA_DIR if DATA_DIR != _DEFAULT_DATA_DIR else common.DATA_DIR)
    d = base / "brand-kits"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_brand_kit(name: str, data_dir: Path | None = None) -> dict[str, Any] | None:
    p = brand_kits_dir(data_dir) / f"{name}.json"
    return read_json(p) if p.is_file() else None


def save_brand_kit(name: str, payload: dict[str, Any], data_dir: Path | None = None) -> Path:
    p = brand_kits_dir(data_dir) / f"{name}.json"
    return write_json(p, payload)


def _draw_platform_badge(draw: ImageDraw.ImageDraw, platform: str, x: int, y: int, sz: int, alpha: int) -> None:
    """Draw a crisp recognizable vector platform badge without external icon files."""
    p = platform.lower()
    if p == "youtube":
        draw.rounded_rectangle((x, y + 2, x + sz, y + sz - 2), radius=max(4, sz // 4), fill=(255, 0, 0, alpha))
        tri = [(x + int(sz * 0.38), y + int(sz * 0.28)), (x + int(sz * 0.38), y + int(sz * 0.72)), (x + int(sz * 0.72), y + sz // 2)]
        draw.polygon(tri, fill=(255, 255, 255, alpha))
    elif p == "instagram":
        draw.rounded_rectangle((x, y, x + sz, y + sz), radius=max(5, sz // 3), fill=(225, 48, 108, alpha))
        pad = max(3, sz // 4)
        draw.ellipse((x + pad, y + pad, x + sz - pad, y + sz - pad), outline=(255, 255, 255, alpha), width=2)
    elif p == "tiktok":
        draw.rounded_rectangle((x, y, x + sz, y + sz), radius=max(5, sz // 3), fill=(20, 20, 24, alpha), outline=(0, 242, 234, alpha), width=2)
        draw.ellipse((x + sz // 4, y + sz // 2, x + int(sz * 0.65), y + int(sz * 0.82)), fill=(255, 0, 80, alpha))
    elif p == "twitch":
        draw.rounded_rectangle((x, y, x + sz, y + sz), radius=max(4, sz // 4), fill=(145, 70, 255, alpha))
        draw.rectangle((x + int(sz * 0.32), y + int(sz * 0.28), x + int(sz * 0.44), y + int(sz * 0.65)), fill=(255, 255, 255, alpha))
        draw.rectangle((x + int(sz * 0.56), y + int(sz * 0.28), x + int(sz * 0.68), y + int(sz * 0.65)), fill=(255, 255, 255, alpha))
    elif p == "kick":
        draw.rounded_rectangle((x, y, x + sz, y + sz), radius=max(4, sz // 4), fill=(83, 252, 24, alpha))
        draw.rectangle((x + int(sz * 0.3), y + int(sz * 0.25), x + int(sz * 0.48), y + int(sz * 0.75)), fill=(10, 10, 10, alpha))
    else:
        draw.ellipse((x, y, x + sz, y + sz), fill=(255, 212, 0, alpha))


def render_brand_watermark(
    cfg: dict[str, Any],
    path: Path,
    social_handles: dict[str, str] | None = None,
    logo_path: str | Path | None = None,
) -> tuple[Path, int, int] | None:
    """Render creator watermark PNG supporting single text, multi-handle icons, and/or channel logo."""
    handles = {k: str(v).strip() for k, v in (social_handles or {}).items() if str(v).strip()}
    text_label = str(cfg.get("watermark") or "").strip()
    logo_file = Path(logo_path).expanduser() if logo_path else None
    has_logo = bool(logo_file and logo_file.is_file())

    if not handles and not text_label and not has_logo:
        return None

    W = int(cfg.get("width", 1080))
    wm_scale = min(1.5, max(0.55, float(cfg.get("watermark_scale", 1.0) or 1.0)))
    size = max(14, int(W * 0.028 * wm_scale))
    font_path = font_file("bold") or font_file("sans")
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    alpha = int(min(1.0, max(0.15, float(cfg.get("watermark_opacity", 0.75)))) * 255)

    icon_sz = int(size * 1.05)
    pad_x = 14
    gap = 10
    entries: list[tuple[str | None, str]] = []
    if handles:
        for plat, handle in handles.items():
            entries.append((plat, handle))
    elif text_label:
        entries.append((None, text_label))

    logo_img = None
    if has_logo and logo_file is not None:
        try:
            with Image.open(logo_file) as raw_logo:
                logo_rgba = raw_logo.convert("RGBA")
                ratio = (icon_sz * 1.35) / max(1, logo_rgba.height)
                logo_img = logo_rgba.resize(
                    (max(12, int(logo_rgba.width * ratio)), max(12, int(logo_rgba.height * ratio))),
                    Image.LANCZOS,
                )
        except Exception:
            logo_img = None

    total_w = pad_x * 2
    if logo_img is not None:
        total_w += logo_img.width + (gap if entries else 0)
    for idx, (plat, txt) in enumerate(entries):
        if idx > 0:
            total_w += gap * 2
        if plat:
            total_w += icon_sz + 6
        total_w += int(font.getlength(txt))

    total_h = max(int(size * 1.75), (logo_img.height + 10) if logo_img else 0)
    img = Image.new("RGBA", (max(32, total_w), total_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=total_h // 2, fill=(10, 12, 18, int(alpha * 0.62)))

    x = pad_x
    if logo_img is not None:
        if alpha < 255:
            r, g, b, a = logo_img.split()
            a = a.point(lambda px: int(px * alpha / 255))
            logo_img = Image.merge("RGBA", (r, g, b, a))
        img.alpha_composite(logo_img, (x, (total_h - logo_img.height) // 2))
        x += logo_img.width + gap

    for idx, (plat, txt) in enumerate(entries):
        if idx > 0:
            # Subtle divider dot
            draw.ellipse((x + gap // 2 - 2, total_h // 2 - 2, x + gap // 2 + 2, total_h // 2 + 2), fill=(255, 255, 255, int(alpha * 0.6)))
            x += gap * 2
        if plat:
            _draw_platform_badge(draw, plat, x, (total_h - icon_sz) // 2, icon_sz, alpha)
            x += icon_sz + 6
        draw.text((x, total_h // 2), txt, font=font, fill=(255, 255, 255, alpha), anchor="lm")
        x += int(font.getlength(txt))

    img.save(path)
    return path, img.width, img.height


def _rect_intersection(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> int:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    return ix * iy


def resolve_safe_watermark_xy(
    pos: str,
    W: int,
    H: int,
    ww: int,
    wh: int,
    cap_y: float = 0.70,
    seam_y: int | None = None,
    avoid_rects: list[tuple[int, int, int, int]] | None = None,
) -> tuple[int, int]:
    """Place watermark inside safe margins while avoiding captions, stack seams, faces, and HUD zones."""
    mx = int(W * 0.04)
    my_top = int(H * 0.035)
    my_bot = int(H * 0.13)

    corners = {
        "top-left": (mx, my_top),
        "top-right": (max(mx, W - ww - mx), my_top),
        "bottom-left": (mx, max(my_top, H - wh - my_bot)),
        "bottom-right": (max(mx, W - ww - mx), max(my_top, H - wh - my_bot)),
    }
    x, y = corners.get(pos, corners["bottom-right"])

    # Collision check with caption band (cap_y*H +/- 90px)
    cap_center = int(H * cap_y)
    if abs((y + wh / 2) - cap_center) < (wh / 2 + 85):
        if pos.startswith("bottom"):
            y = max(my_top, cap_center - 130 - wh)
    # Collision check with stack seam title area
    if seam_y is not None and abs((y + wh / 2) - seam_y) < (wh / 2 + 45):
        y = max(my_top, my_top if y <= seam_y else seam_y + 60)

    if avoid_rects:
        def _penalty(cx: int, cy: int) -> int:
            cand = (cx, cy, ww, wh)
            pen = sum(_rect_intersection(cand, r) for r in avoid_rects)
            if abs((cy + wh / 2) - cap_center) < (wh / 2 + 75):
                pen += ww * wh
            if seam_y is not None and abs((cy + wh / 2) - seam_y) < (wh / 2 + 40):
                pen += ww * wh // 2
            return pen

        best = (x, y)
        best_pen = _penalty(x, y)
        if best_pen > 0:
            order = [pos] + [p for p in ("top-right", "top-left", "bottom-right", "bottom-left") if p != pos]
            for alt_pos in order:
                ax, ay = corners[alt_pos]
                p_val = _penalty(ax, ay)
                if p_val < best_pen:
                    best, best_pen = (ax, ay), p_val
                if best_pen == 0:
                    break
        x, y = best

    return max(0, min(W - ww, x)), max(0, min(H - wh, y))


def watermark_overlay_filter(
    v_label: str,
    in_idx: int,
    out_label: str,
    x: int,
    y: int,
    length: float,
    mode: str = "persistent",
    fade_sec: float = 0.45,
    timed_sec: float | None = None,
) -> str:
    """Build FFmpeg overlay filter for persistent, fade-animated, or timed watermarks."""
    mode_norm = str(mode or "persistent").lower()
    fade = min(2.5, max(0.0, float(fade_sec or 0.45)))
    if mode_norm == "timed":
        vis = min(max(2.0, float(timed_sec or min(6.0, length * 0.45))), max(2.2, length - 0.35))
        start_t = 0.30
        out_t = max(start_t + 0.5, start_t + vis - fade)
        end_t = start_t + vis
        return (
            f"[{in_idx}:v]format=rgba,"
            f"fade=t=in:st={start_t:.2f}:d={fade:.2f}:alpha=1,"
            f"fade=t=out:st={out_t:.2f}:d={fade:.2f}:alpha=1[wm_{in_idx}];"
            f"[{v_label}][wm_{in_idx}]overlay={max(0, x)}:{max(0, y)}:enable='between(t,{start_t:.2f},{end_t:.2f})'[{out_label}]"
        )
    if mode_norm == "animated" and length > 1.2:
        start_t = 0.25
        out_t = max(start_t + 0.4, length - fade - 0.15)
        return (
            f"[{in_idx}:v]format=rgba,"
            f"fade=t=in:st={start_t:.2f}:d={fade:.2f}:alpha=1,"
            f"fade=t=out:st={out_t:.2f}:d={fade:.2f}:alpha=1[wm_{in_idx}];"
            f"[{v_label}][wm_{in_idx}]overlay={max(0, x)}:{max(0, y)}[{out_label}]"
        )
    return f"[{v_label}][{in_idx}:v]overlay={max(0, x)}:{max(0, y)}[{out_label}]"


def render_cta_banner(text: str, cfg: dict[str, Any], path: Path) -> tuple[Path, int, int] | None:
    """Render an optional call-to-action pill banner (e.g. 'Follow for more')."""
    if not text or not str(text).strip():
        return None
    W = int(cfg.get("width", 1080))
    size = max(28, int(W * 0.038))
    font_path = font_file("bold") or font_file("sans")
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default(size)
    label = str(text).strip()
    pw = int(font.getlength(label)) + 44
    ph = int(size * 1.8)
    img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=(255, 212, 0, 235))
    draw.text((pw // 2, ph // 2), label, font=font, fill=(17, 17, 17, 255), anchor="mm")
    img.save(path)
    return path, img.width, img.height
