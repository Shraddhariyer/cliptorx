"""Creator brand kits, multi-handle social watermarks, logos, CTA cards, and collision avoidance."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from . import common, migration
from .common import DATA_DIR, font_file, read_json, write_json

_DEFAULT_DATA_DIR = DATA_DIR


def brand_kits_dir(data_dir: Path | None = None) -> Path:
    base = data_dir or (DATA_DIR if DATA_DIR != _DEFAULT_DATA_DIR else common.DATA_DIR)
    migration.auto_migrate_if_needed(base)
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


def platform_safe_hazards(
    W: int,
    H: int,
    has_progress_bar: bool = False,
) -> tuple[int, int, int, list[tuple[int, int, int, int]]]:
    """Return (side_margin, top_safe_y, bottom_safe_y, soft_ui_hazards) for Shorts/Reels/TikTok UI chrome."""
    portrait = H >= W
    mx = max(16, int(W * 0.04))
    top_safe = max(16, int(H * (0.04 if portrait else 0.03)))
    bot_margin = int(H * (0.135 if portrait else 0.06))
    if has_progress_bar:
        bot_margin = max(bot_margin, 24)
    bot_safe = max(top_safe + 40, H - bot_margin)
    soft_ui: list[tuple[int, int, int, int]] = []
    if portrait:
        # Platform right-edge engagement rail (Like/Comment/Share) & bottom description band
        soft_ui.append((int(W * 0.85), int(H * 0.45), W - int(W * 0.85), int(H * 0.42)))
    return mx, top_safe, bot_safe, soft_ui


def caption_safe_rect(
    W: int,
    H: int,
    cap_y: float,
    has_captions: bool,
    preset: str = "hormozi",
) -> tuple[int, int, int, int] | None:
    """Estimate the vertical bounding band occupied by burned-in captions."""
    if not has_captions or str(preset or "").lower() == "none":
        return None
    band_h = max(110, int(H * 0.115))
    cy = int(H * float(cap_y or 0.70))
    return (int(W * 0.08), max(0, cy - band_h // 2), int(W * 0.84), band_h)


def _score_candidate(
    x: int,
    y: int,
    ow: int,
    oh: int,
    pref: tuple[int, int],
    W: int,
    H: int,
    mx: int,
    top_safe: int,
    bot_safe: int,
    hard_hazards: list[tuple[int, int, int, int]],
    soft_hazards: list[tuple[int, int, int, int]],
) -> tuple[int, int, int, int, int]:
    cx = max(mx, min(max(mx, W - ow - mx), int(x)))
    cy = max(top_safe, min(max(top_safe, bot_safe - oh), int(y)))
    cand = (cx, cy, ow, oh)
    hard_px = sum(_rect_intersection(cand, r) for r in hard_hazards)
    soft_px = sum(_rect_intersection(cand, r) for r in soft_hazards)
    dist = abs(cx - pref[0]) + abs(cy - pref[1])
    return cx, cy, hard_px, soft_px, dist


def pick_non_colliding_rect(
    ow: int,
    oh: int,
    candidates: list[tuple[int, int]],
    W: int,
    H: int,
    hard_hazards: list[tuple[int, int, int, int]],
    soft_hazards: list[tuple[int, int, int, int]] | None = None,
    has_progress_bar: bool = False,
) -> tuple[int, int, int, int]:
    """Evaluate candidate overlay positions and return (x, y, hard_overlap_px, soft_overlap_px)."""
    mx, top_safe, bot_safe, ui_soft = platform_safe_hazards(W, H, has_progress_bar=has_progress_bar)
    all_soft = list(soft_hazards or []) + ui_soft
    pref = candidates[0] if candidates else (mx, top_safe)
    best: tuple[int, int, int, int, int] | None = None
    for px, py in candidates:
        scored = _score_candidate(px, py, ow, oh, pref, W, H, mx, top_safe, bot_safe, hard_hazards, all_soft)
        if best is None or (scored[2], scored[3], scored[4]) < (best[2], best[3], best[4]):
            best = scored
        if best[2] == 0 and best[3] == 0:
            break
    assert best is not None
    return best[0], best[1], best[2], best[3]


def resolve_title_placement(
    W: int,
    H: int,
    tw: int,
    th: int,
    look: str,
    seam_y: int | None,
    cfg: dict[str, Any],
    face_rects: list[tuple[int, int, int, int]],
    hud_rects: list[tuple[int, int, int, int]],
    gameplay_rect: tuple[int, int, int, int] | None,
    caption_band: tuple[int, int, int, int] | None,
    has_progress_bar: bool = False,
) -> dict[str, Any]:
    """Place title card clear of facecam boxes, HUDs, caption bands, and safe zones."""
    mx, top_safe, bot_safe, _ = platform_safe_hazards(W, H, has_progress_bar=has_progress_bar)
    pref_y = int(seam_y - th // 2) if seam_y else max(top_safe, int(H * float(cfg.get("title_top", 0.07))))
    pref_x = (W - tw) // 2

    candidates: list[tuple[int, int]] = [(pref_x, pref_y)]
    if look == "pip" and face_rects:
        pip_bottom = max(fy + fh for _fx, fy, _fw, fh in face_rects)
        pip_left = min(fx for fx, _fy, _fw, _fh in face_rects)
        pip_right = max(fx + fw for fx, _fy, fw, _fh in face_rects)
        fg_y = gameplay_rect[1] if gameplay_rect else int(H * 0.34)
        # Prefer centered title right below PiP box and above gameplay strip when space permits
        if pip_bottom + 14 + th <= fg_y - 10:
            candidates.insert(0, (pref_x, pip_bottom + 16))
        # Also offer side-by-side placement opposite the PiP facecam
        if pip_left > W * 0.45:
            candidates.append((mx, max(top_safe, int(H * float(cfg.get("title_top", 0.07))))))
        else:
            candidates.append((max(mx, W - mx - tw), max(top_safe, int(H * float(cfg.get("title_top", 0.07))))))
        if pip_right:  # clean unused var hint avoided; also try bottom open space above captions
            fg_bot = (gameplay_rect[1] + gameplay_rect[3]) if gameplay_rect else int(H * 0.66)
            candidates.append((pref_x, min(bot_safe - th, fg_bot + 16)))
    elif look == "blur" and gameplay_rect:
        fg_y = gameplay_rect[1]
        candidates.insert(0, (pref_x, max(top_safe, min(pref_y, fg_y - th - 14))))
    else:
        candidates.append((pref_x, top_safe))
        if caption_band:
            candidates.append((pref_x, max(top_safe, caption_band[1] - th - 18)))

    hard: list[tuple[int, int, int, int]] = list(face_rects) + list(hud_rects)
    if caption_band:
        hard.append(caption_band)
    if look in ("pip", "blur") and gameplay_rect:
        hard.append(gameplay_rect)

    x, y, hard_ov, soft_ov = pick_non_colliding_rect(
        tw, th, candidates, W, H, hard_hazards=hard, has_progress_bar=has_progress_bar
    )
    return {
        "x": x,
        "y": y,
        "w": tw,
        "h": th,
        "hard_overlap": hard_ov,
        "soft_overlap": soft_ov,
        "relocated": (abs(x - pref_x) > 12 or abs(y - pref_y) > 12),
    }


def resolve_lower_third_placement(
    W: int,
    H: int,
    lw: int,
    lh: int,
    placed_rects: list[tuple[int, int, int, int]],
    face_rects: list[tuple[int, int, int, int]],
    hud_rects: list[tuple[int, int, int, int]],
    gameplay_rect: tuple[int, int, int, int] | None,
    caption_band: tuple[int, int, int, int] | None,
    has_progress_bar: bool = False,
) -> dict[str, Any]:
    """Place opening lower-third safely above/below captions and away from faces & HUDs."""
    mx, top_safe, bot_safe, _ = platform_safe_hazards(W, H, has_progress_bar=has_progress_bar)
    candidates: list[tuple[int, int]] = []
    if caption_band:
        # Below caption band inside safe bottom margin, or directly above caption band
        if caption_band[1] + caption_band[3] + 16 + lh <= bot_safe:
            candidates.append((mx, caption_band[1] + caption_band[3] + 16))
        if gameplay_rect:
            fg_bot = gameplay_rect[1] + gameplay_rect[3]
            if fg_bot + 12 + lh <= caption_band[1] - 10:
                candidates.append((mx, fg_bot + 14))
        candidates.append((mx, max(top_safe, caption_band[1] - lh - 18)))
    candidates.extend([
        (mx, max(top_safe, bot_safe - lh - 12)),
        (mx, top_safe + 12),
    ])
    hard = list(placed_rects) + list(face_rects) + list(hud_rects)
    if caption_band:
        hard.append(caption_band)
    x, y, hard_ov, soft_ov = pick_non_colliding_rect(
        lw, lh, candidates, W, H, hard_hazards=hard, soft_hazards=([gameplay_rect] if gameplay_rect else None),
        has_progress_bar=has_progress_bar,
    )
    return {"x": x, "y": y, "w": lw, "h": lh, "hard_overlap": hard_ov, "soft_overlap": soft_ov}


def resolve_cta_placement(
    W: int,
    H: int,
    cw: int,
    ch: int,
    placement: str,
    placed_rects: list[tuple[int, int, int, int]],
    face_rects: list[tuple[int, int, int, int]],
    hud_rects: list[tuple[int, int, int, int]],
    gameplay_rect: tuple[int, int, int, int] | None,
    caption_band: tuple[int, int, int, int] | None,
    has_progress_bar: bool = False,
) -> dict[str, Any]:
    """Place CTA pill respecting `placement` ('end', 'bottom', 'top') without covering captions or HUD."""
    mx, top_safe, bot_safe, _ = platform_safe_hazards(W, H, has_progress_bar=has_progress_bar)
    mode = str(placement or "end").lower()
    cx = (W - cw) // 2
    candidates: list[tuple[int, int]] = []
    if mode == "top":
        candidates.append((cx, top_safe + 14))
        if gameplay_rect and gameplay_rect[1] - ch - 14 >= top_safe:
            candidates.append((cx, gameplay_rect[1] - ch - 14))
    else:
        if caption_band and caption_band[1] + caption_band[3] + 14 + ch <= bot_safe:
            candidates.append((cx, caption_band[1] + caption_band[3] + 14))
        candidates.append((cx, max(top_safe, bot_safe - ch - 6)))
        if caption_band:
            candidates.append((cx, max(top_safe, caption_band[1] - ch - 16)))
        if gameplay_rect and gameplay_rect[1] - ch - 14 >= top_safe:
            candidates.append((cx, gameplay_rect[1] - ch - 14))

    hard = list(placed_rects) + list(face_rects) + list(hud_rects)
    if caption_band:
        hard.append(caption_band)
    x, y, hard_ov, soft_ov = pick_non_colliding_rect(
        cw, ch, candidates, W, H, hard_hazards=hard, soft_hazards=([gameplay_rect] if gameplay_rect else None),
        has_progress_bar=has_progress_bar,
    )
    return {"x": x, "y": y, "w": cw, "h": ch, "hard_overlap": hard_ov, "soft_overlap": soft_ov}


def resolve_watermark_placement(
    pos: str,
    W: int,
    H: int,
    ww: int,
    wh: int,
    placed_rects: list[tuple[int, int, int, int]],
    face_rects: list[tuple[int, int, int, int]],
    hud_rects: list[tuple[int, int, int, int]],
    gameplay_rect: tuple[int, int, int, int] | None,
    caption_band: tuple[int, int, int, int] | None,
    seam_y: int | None = None,
    has_progress_bar: bool = False,
) -> dict[str, Any]:
    """Place watermark inside safe corners or open safe strips clear of faces, HUDs, captions, and overlays."""
    mx, top_safe, bot_safe, _ = platform_safe_hazards(W, H, has_progress_bar=has_progress_bar)
    corners = {
        "top-left": (mx, top_safe),
        "top-right": (max(mx, W - ww - mx), top_safe),
        "bottom-left": (mx, max(top_safe, bot_safe - wh)),
        "bottom-right": (max(mx, W - ww - mx), max(top_safe, bot_safe - wh)),
    }
    pref = corners.get(pos, corners["bottom-right"])
    order = [pos] + [p for p in ("top-right", "top-left", "bottom-left", "bottom-right") if p != pos]
    candidates = [corners[p] for p in order]
    if gameplay_rect:
        fg_bot = gameplay_rect[1] + gameplay_rect[3]
        candidates.append((mx, max(top_safe, fg_bot + 14)))
    if caption_band:
        candidates.append((mx, max(top_safe, caption_band[1] - wh - 16)))

    hard = list(placed_rects) + list(face_rects) + list(hud_rects)
    if caption_band:
        hard.append(caption_band)
    if seam_y is not None:
        hard.append((int(W * 0.15), max(0, seam_y - 36), int(W * 0.70), 72))

    x, y, hard_ov, soft_ov = pick_non_colliding_rect(
        ww, wh, candidates, W, H,
        hard_hazards=hard,
        soft_hazards=([gameplay_rect] if gameplay_rect else None),
        has_progress_bar=has_progress_bar,
    )
    return {
        "x": x,
        "y": y,
        "w": ww,
        "h": wh,
        "hard_overlap": hard_ov,
        "soft_overlap": soft_ov,
        "relocated": (abs(x - pref[0]) > 12 or abs(y - pref[1]) > 12),
    }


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
