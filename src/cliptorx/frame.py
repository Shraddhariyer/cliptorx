"""Smart framing and multi-speaker tracking: stack, crop (with active-speaker switching), duo, blur, and punch zoom."""

from __future__ import annotations

import subprocess

import numpy as np

from .common import even, model_path, say, writable_models_dir

FACE_MODEL_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
_face_model_attempted = False


def ensure_face_model():
    """Return path to the YuNet face model, downloading it once (~230 KB) if missing."""
    global _face_model_attempted
    model = model_path("face_yunet.onnx")
    if model.exists() and model.stat().st_size > 10_000:
        return model
    if _face_model_attempted:
        return model
    _face_model_attempted = True
    dest = writable_models_dir() / "face_yunet.onnx"
    try:
        import urllib.request

        tmp = dest.with_suffix(".onnx.part")
        say("  downloading face detector for smart framing (~230 KB, one time)...", "step")
        urllib.request.urlretrieve(FACE_MODEL_URL, tmp)
        if tmp.stat().st_size > 10_000:
            tmp.replace(dest)
            return dest
        tmp.unlink(missing_ok=True)
    except Exception as exc:  # noqa: BLE001
        say(f"  face detector unavailable ({str(exc)[:80]}); framing will fall back to blur", "warn")
    return model

SAMPLE_W = 640
SAMPLE_FPS = 2
MAX_SAMPLES = 90

GAME_LAYOUT_PRESETS: dict[str, dict[str, object]] = {
    "valorant": {
        "default_layout": "stack",
        "hud_rects": [
            ("minimap", 0.01, 0.02, 0.19, 0.28),
            ("scoreboard", 0.30, 0.01, 0.40, 0.09),
            ("killfeed", 0.78, 0.04, 0.21, 0.22),
            ("health", 0.28, 0.85, 0.44, 0.14),
        ],
    },
    "cs2": {
        "default_layout": "stack",
        "hud_rects": [
            ("minimap", 0.01, 0.02, 0.21, 0.29),
            ("scoreboard", 0.35, 0.01, 0.30, 0.09),
            ("killfeed", 0.76, 0.03, 0.23, 0.24),
            ("health", 0.02, 0.86, 0.22, 0.12),
        ],
    },
    "bgmi": {
        "default_layout": "pip",
        "hud_rects": [
            ("minimap", 0.77, 0.02, 0.22, 0.27),
            ("killfeed", 0.02, 0.08, 0.24, 0.20),
            ("health", 0.32, 0.87, 0.36, 0.11),
        ],
    },
    "gta": {
        "default_layout": "pip",
        "hud_rects": [
            ("minimap", 0.01, 0.72, 0.20, 0.26),
            ("status", 0.78, 0.04, 0.20, 0.18),
        ],
    },
    "minecraft": {
        "default_layout": "stack",
        "hud_rects": [
            ("hotbar", 0.24, 0.87, 0.52, 0.12),
            ("scoreboard", 0.82, 0.30, 0.17, 0.35),
        ],
    },
}


def sample(path, start: float, length: float, info: dict) -> tuple[np.ndarray, float]:
    """Extract low-res BGR frames from [start, start+length), returning (frames, scale_to_source)."""
    h = even(info["height"] * SAMPLE_W / info["width"])
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error",
        "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.2, length):.3f}",
        "-i", str(path), "-an",
        "-vf", f"fps={SAMPLE_FPS},scale={SAMPLE_W}:{h}",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
    ]
    try:
        raw = subprocess.run(cmd, capture_output=True, timeout=120).stdout
    except subprocess.TimeoutExpired:
        raw = b""
    size = SAMPLE_W * h * 3
    n = len(raw) // size
    if not n:
        return np.zeros((0, h, SAMPLE_W, 3), np.uint8), info["width"] / SAMPLE_W
    frames = np.frombuffer(raw[: n * size], np.uint8).reshape(n, h, SAMPLE_W, 3)
    if n > MAX_SAMPLES:
        frames = frames[np.linspace(0, n - 1, MAX_SAMPLES).astype(int)]
    return frames, info["width"] / SAMPLE_W


def faces(frames: np.ndarray) -> list[tuple[int, float, float, float, float, tuple[float, float, float, float] | None]]:
    """Detect faces + optional mouth ROI across sampled frames.

    Returns list of (frame_index, x, y, w, h, mouth_box_or_none) in sample pixels.
    """
    if not len(frames):
        return []
    import cv2
    try:
        cv2.setLogLevel(2)
    except AttributeError:
        pass
    h, w = frames.shape[1:3]
    model = ensure_face_model()
    out = []
    used_yunet = False
    if model.exists() and hasattr(cv2, "FaceDetectorYN"):
        try:
            det = cv2.FaceDetectorYN.create(str(model), "", (w, h), 0.52, 0.3, 50)
            for i, f in enumerate(frames):
                _, found = det.detect(np.ascontiguousarray(f))
                for row in ([] if found is None else found):
                    x, y, fw, fh = [float(v) for v in row[:4]]
                    if fw > 6 and fh > 6:
                        # YuNet landmarks: [10]=rcm_x, [11]=rcm_y, [12]=lcm_x, [13]=lcm_y
                        mouth = None
                        if len(row) >= 14:
                            mx0 = min(float(row[10]), float(row[12])) - 0.15 * fw
                            mx1 = max(float(row[10]), float(row[12])) + 0.15 * fw
                            my_c = (float(row[11]) + float(row[13])) / 2.0
                            mh = max(6.0, 0.25 * fh)
                            mouth = (mx0, my_c - mh / 2, max(6.0, mx1 - mx0), mh)
                        out.append((i, x, y, fw, fh, mouth))
            used_yunet = True
        except Exception:
            out.clear()

    detected_frames = {d[0] for d in out}
    if not used_yunet or len(detected_frames) < max(3, int(len(frames) * 0.35)):
        cascade_cls = getattr(cv2, "CascadeClassifier", None) or (
            getattr(cv2.objdetect, "CascadeClassifier", None) if hasattr(cv2, "objdetect") else None
        )
        haar_dir = getattr(getattr(cv2, "data", None), "haarcascades", "")
        if cascade_cls is not None and haar_dir:
            try:
                frontal = cascade_cls(haar_dir + "haarcascade_frontalface_default.xml")
                profile = cascade_cls(haar_dir + "haarcascade_profileface.xml")
                upper = cascade_cls(haar_dir + "haarcascade_upperbody.xml")
                for i, f in enumerate(frames):
                    if i in detected_frames:
                        continue
                    gray = cv2.equalizeHist(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY))
                    frame_hits: list[tuple[float, float, float, float]] = []
                    if not frontal.empty():
                        for x, y, fw, fh in frontal.detectMultiScale(gray, 1.1, 4, minSize=(14, 14)):
                            frame_hits.append((float(x), float(y), float(fw), float(fh)))
                    if not frame_hits and not profile.empty():
                        for x, y, fw, fh in profile.detectMultiScale(gray, 1.1, 4, minSize=(14, 14)):
                            frame_hits.append((float(x), float(y), float(fw), float(fh)))
                        if not frame_hits:
                            flipped = cv2.flip(gray, 1)
                            for x, y, fw, fh in profile.detectMultiScale(flipped, 1.1, 4, minSize=(14, 14)):
                                frame_hits.append((float(w - x - fw), float(y), float(fw), float(fh)))
                    if not frame_hits and not upper.empty():
                        for x, y, uw, uh in upper.detectMultiScale(gray, 1.1, 3, minSize=(36, 36)):
                            # Estimate head region inside upper-body bounding box
                            fw, fh = uw * 0.42, uh * 0.42
                            fx = x + (uw - fw) * 0.5
                            fy = y + uh * 0.08
                            frame_hits.append((float(fx), float(fy), float(fw), float(fh)))
                    for fx, fy, fw, fh in frame_hits[:2]:
                        mouth = (float(fx + 0.2 * fw), float(fy + 0.62 * fh), float(0.6 * fw), float(0.28 * fh))
                        out.append((i, fx, fy, fw, fh, mouth))
            except Exception:
                pass
    return out


def tracks(dets: list, frames: np.ndarray) -> list[dict]:
    """Cluster frame detections into temporal/spatial face tracks with alive + mouth_activity stats."""
    if not dets:
        return []
    n, h, w = len(frames), frames.shape[1], frames.shape[2]
    groups: list[dict] = []
    for d in sorted(dets, key=lambda x: (x[0], -x[3] * x[4])):
        f_idx = int(d[0])
        cx, cy = d[1] + d[3] / 2, d[2] + d[4] / 2
        best_g = None
        best_dist = float("inf")
        for g in groups:
            dt = f_idx - int(g["last_frame"])
            if dt == 0:
                # Two faces in the exact same frame only merge if nearly identical box
                if abs(cx - g["last_cx"]) < 0.05 * w and abs(cy - g["last_cy"]) < 0.08 * h:
                    best_g = g
                    break
                continue
            max_dx = min(0.34, 0.09 + 0.045 * min(dt, 8)) * w
            max_dy = min(0.22, 0.12 + 0.02 * min(dt, 8)) * h
            dx, dy = abs(cx - g["last_cx"]), abs(cy - g["last_cy"])
            if dx < max_dx and dy < max_dy and (dx + dy) < best_dist:
                best_dist = dx + dy
                best_g = g
        if best_g is not None:
            best_g["items"].append(d)
            k = len(best_g["items"])
            best_g["cx"] += (cx - best_g["cx"]) / k
            best_g["cy"] += (cy - best_g["cy"]) / k
            best_g["last_cx"] = cx
            best_g["last_cy"] = cy
            best_g["last_frame"] = f_idx
        else:
            groups.append({
                "cx": cx,
                "cy": cy,
                "last_cx": cx,
                "last_cy": cy,
                "last_frame": f_idx,
                "items": [d],
            })

    gray = frames.mean(axis=3)
    out: list[dict] = []
    for g in groups:
        idx = sorted({d[0] for d in g["items"]})
        box = np.median(np.array([d[1:5] for d in g["items"]]), axis=0)
        x, y, bw, bh = [int(v) for v in box]
        patch = gray[:, max(0, y):y + max(2, bh), max(0, x):x + max(2, bw)]
        motion = float(np.abs(np.diff(patch, axis=0)).mean()) if len(patch) > 1 else 0.0

        # Estimate per-frame mouth motion ONLY on consecutive frames where this face was detected
        mouth_series = np.zeros(n, dtype=np.float32)
        mouth_boxes = [d[5] for d in g["items"] if d[5] is not None]
        if mouth_boxes:
            mb = np.median(np.array(mouth_boxes), axis=0)
            mx, my, mw, mh = [int(v) for v in mb]
            mx0, mx1 = max(0, mx), min(w, mx + max(4, mw))
            my0, my1 = max(0, my), min(h, my + max(4, mh))
            if mx1 > mx0 and my1 > my0:
                mp = gray[:, my0:my1, mx0:mx1]
                if len(mp) > 1:
                    diffs = np.abs(np.diff(mp, axis=0)).mean(axis=(1, 2))
                    idx_set = set(idx)
                    for fi in range(1, n):
                        if fi in idx_set and (fi - 1) in idx_set:
                            mouth_series[fi] = diffs[fi - 1]

        out.append({
            "track_id": len(out),
            "box": tuple(float(v) for v in box),
            "presence": len(idx) / max(1, n),
            "size": float(box[2] / w),
            "alive": motion > 1.2,
            "items": g["items"],
            "mouth_series": mouth_series,
            "cx": float((box[0] + box[2] / 2) / w),
            "cy": float((box[1] + box[3] / 2) / h),
        })
    sorted_tracks = sorted(out, key=lambda t: -t["presence"])
    for tid, trk in enumerate(sorted_tracks):
        trk["track_id"] = tid
    return sorted_tracks


def cam_box(frames: np.ndarray, face: tuple[float, float, float, float]) -> tuple[tuple[float, float, float, float], str]:
    """Detect facecam overlay box around `face` using persistent Canny borders or face proportions."""
    import cv2
    n, H, W = frames.shape[:3]
    fx, fy, fw, fh = face
    persist = np.zeros((H, W), np.float32)
    for f in frames:
        persist += cv2.Canny(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), 60, 150) > 0
    persist /= max(1, n)
    persist = cv2.dilate(persist, np.ones((3, 3), np.uint8))

    xs = slice(int(max(0, fx - fw)), int(min(W, fx + 2 * fw)))
    ys = slice(int(max(0, fy - 0.5 * fh)), int(min(H, fy + 2 * fh)))
    rows = persist[:, xs].mean(axis=1)
    cols = persist[ys, :].mean(axis=0)

    def strongest(scores, a, b, edge):
        a, b = int(max(0, a)), int(min(len(scores), b))
        if b - a < 2:
            return edge
        seg = scores[a:b]
        k = int(np.argmax(seg))
        if seg[k] >= 0.6:
            return a + k
        return edge

    top = strongest(rows, fy - 4.0 * fh, fy - 0.3 * fh, 0 if fy - 4.0 * fh <= 0 else None)
    bottom = strongest(rows, fy + 1.4 * fh, fy + 5.0 * fh, H if fy + 5.0 * fh >= H else None)
    left = strongest(cols, fx - 6.0 * fw, fx - 0.3 * fw, 0 if fx - 6.0 * fw <= 0 else None)
    right = strongest(cols, fx + 1.3 * fw, fx + 7.0 * fw, W if fx + 7.0 * fw >= W else None)
    if None not in (top, bottom, left, right):
        bw, bh = right - left, bottom - top
        if (
            2.0 * fw <= bw <= 10 * fw
            and 1.8 * fh <= bh <= 7 * fh
            and bw <= 0.65 * W
            and bh <= 0.75 * H
            and 0.6 <= bw / bh <= 2.6
        ):
            return (float(left), float(top), float(bw), float(bh)), "overlay edges"
    bw = min(4.5 * fw, 0.6 * W)
    bh = min(bw * 0.75, 0.7 * H)
    x0 = min(max(fx + fw / 2 - bw / 2, 0), W - bw)
    y0 = min(max(fy + fh / 2 - 0.42 * bh, 0), H - bh)
    return (x0, y0, bw, bh), "face size"


def blur_graph(cfg: dict, info: dict) -> str:
    W, H = int(cfg["width"]), int(cfg["height"])
    return (
        f"[0:v]split=2[bg0][fg0];"
        f"[bg0]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
        f"boxblur=24:2,eq=brightness=-0.10[bg1];"
        f"[fg0]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1[fg1];"
        f"[bg1][fg1]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[framed]"
    )


def detect_hud_zones(frames: np.ndarray, game_preset: str | None = None) -> dict:
    """Detect low-motion, high-contrast HUD corners (minimap/scoreboard/killfeed) across sampled frames."""
    preset_key = str(game_preset or "").strip().lower()
    preset = GAME_LAYOUT_PRESETS.get(preset_key)
    hud_rects: list[tuple[str, float, float, float, float]] = list(preset["hud_rects"]) if preset else []  # type: ignore[index]
    minimap_corner: str | None = None
    for name, rx, ry, _rw, _rh in hud_rects:
        if name == "minimap":
            minimap_corner = f"{'top' if ry < 0.5 else 'bottom'}-{'left' if rx < 0.5 else 'right'}"
            break

    if len(frames) >= 2:
        f32 = frames.astype(np.float32)
        gray = f32.mean(axis=3)  # (N, H, W)
        t_std = gray.std(axis=0)  # static overlays have low temporal std
        mean_g = gray.mean(axis=0)
        grad = np.abs(np.diff(mean_g, axis=1, prepend=mean_g[:, :1])) + np.abs(np.diff(mean_g, axis=0, prepend=mean_g[:1, :]))
        h, w = mean_g.shape
        zones = {
            "top-left": (0.01, 0.02, 0.24, 0.28),
            "top-right": (0.75, 0.02, 0.24, 0.28),
            "bottom-left": (0.01, 0.72, 0.24, 0.26),
            "bottom-right": (0.75, 0.72, 0.24, 0.26),
            "top-center": (0.30, 0.01, 0.40, 0.12),
        }
        existing_names = {r[0] for r in hud_rects}
        for z_name, (rx, ry, rw, rh) in zones.items():
            x0, x1 = int(rx * w), min(w, int((rx + rw) * w))
            y0, y1 = int(ry * h), min(h, int((ry + rh) * h))
            if x1 <= x0 + 4 or y1 <= y0 + 4:
                continue
            z_grad = float(grad[y0:y1, x0:x1].mean())
            z_motion = float(t_std[y0:y1, x0:x1].mean())
            # Static UI badges/minimaps show sharper text/line edges than temporal blur/motion
            if z_grad > 4.5 and z_motion < 12.0 and z_name not in existing_names:
                hud_rects.append((z_name, rx, ry, rw, rh))
                if minimap_corner is None and z_name != "top-center":
                    minimap_corner = z_name

    return {
        "preset": preset_key or None,
        "minimap_corner": minimap_corner,
        "hud_rects": hud_rects,
    }


def _hud_shift_gameplay_x(
    gx: float,
    gw: float,
    sw: int,
    cam: tuple[float, float, float, float],
    hud_rects: list[tuple[str, float, float, float, float]] | None,
) -> float:
    """Nudge gameplay crop horizontally so centered HUD/action stays inside crop while avoiding cam box."""
    x, _y, w, _h = cam
    out_x = gx
    if out_x < x + w and out_x + gw > x:
        if x + w / 2 < sw / 2:
            out_x = min(sw - gw, out_x + min(x + w - out_x, 0.5 * (sw - gw - out_x)))
        else:
            out_x = max(0.0, out_x - min(out_x + gw - x, 0.5 * out_x))
    # Prefer centering around non-cam HUD priority zone (e.g. scoreboard at top-center) when crop allows
    if hud_rects:
        for name, rx, _ry, rw, _rh in hud_rects:
            if name in ("scoreboard", "top-center", "hotbar"):
                hx_mid = (rx + rw / 2) * sw
                if hx_mid < out_x:
                    out_x = max(0.0, hx_mid - gw * 0.25)
                elif hx_mid > out_x + gw:
                    out_x = min(sw - gw, hx_mid - gw * 0.75)
                break
    return max(0.0, min(float(sw - gw), out_x))


def stack_graph(
    cfg: dict,
    info: dict,
    cam: tuple[float, float, float, float],
    hud_info: dict | None = None,
) -> tuple[str, int]:
    """Facecam panel on top, gameplay panel below."""
    W, H = int(cfg["width"]), int(cfg["height"])
    top = even(H * cfg["cam_share"])
    low = H - top
    sw, sh = info["width"], info["height"]
    x, y, w, h = cam
    aim = W / top
    cw, ch = (h * aim, h) if w / h > aim else (w, w / aim)
    cx = min(max(x + (w - cw) / 2, 0), sw - cw)
    cy = min(max(y + (h - ch) / 2, 0), sh - ch)
    gw = min(sw, sh * W / low)
    gx = _hud_shift_gameplay_x(
        (sw - gw) / 2,
        gw,
        sw,
        cam,
        (hud_info or {}).get("hud_rects") if cfg.get("preserve_hud", True) else None,
    )
    return (
        f"[0:v]split=2[c0][g0];"
        f"[c0]crop={even(cw)}:{even(ch)}:{even(cx)}:{even(cy)},"
        f"scale={W}:{top}:flags=lanczos,setsar=1[c1];"
        f"[g0]crop={even(gw)}:{even(sh)}:{even(gx)}:0,"
        f"scale={W}:{low}:flags=lanczos,setsar=1[g1];"
        f"[c1][g1]vstack=inputs=2,format=yuv420p[framed]"
    ), top


def stack_bottom_graph(
    cfg: dict,
    info: dict,
    cam: tuple[float, float, float, float],
    hud_info: dict | None = None,
) -> tuple[str, int]:
    """Gameplay panel on top, facecam panel cleanly stacked at the bottom."""
    W, H = int(cfg["width"]), int(cfg["height"])
    cam_h = even(H * cfg["cam_share"])
    game_h = H - cam_h
    sw, sh = info["width"], info["height"]
    x, y, w, h = cam
    aim = W / cam_h
    cw, ch = (h * aim, h) if w / h > aim else (w, w / aim)
    cx = min(max(x + (w - cw) / 2, 0), sw - cw)
    cy = min(max(y + (h - ch) / 2, 0), sh - ch)
    gw = min(sw, sh * W / game_h)
    gx = _hud_shift_gameplay_x(
        (sw - gw) / 2,
        gw,
        sw,
        cam,
        (hud_info or {}).get("hud_rects") if cfg.get("preserve_hud", True) else None,
    )
    return (
        f"[0:v]split=2[g0][c0];"
        f"[g0]crop={even(gw)}:{even(sh)}:{even(gx)}:0,"
        f"scale={W}:{game_h}:flags=lanczos,setsar=1[g1];"
        f"[c0]crop={even(cw)}:{even(ch)}:{even(cx)}:{even(cy)},"
        f"scale={W}:{cam_h}:flags=lanczos,setsar=1[c1];"
        f"[g1][c1]vstack=inputs=2,format=yuv420p[framed]"
    ), game_h


def pip_graph(
    cfg: dict,
    info: dict,
    cam: tuple[float, float, float, float],
    hud_info: dict | None = None,
) -> tuple[str, int | None, tuple[int, int, int, int]]:
    """Full-width gameplay preserved on blurred backdrop with crisp PiP facecam in an open HUD corner."""
    W, H = int(cfg["width"]), int(cfg["height"])
    sw, sh = info["width"], info["height"]
    x, y, w, h = cam
    pip_w = even(min(W * 0.36, max(160, W * 0.34)))
    cam_ratio = max(0.55, min(1.8, h / max(1.0, w)))
    pip_h = even(pip_w * cam_ratio)
    cw, ch = even(min(sw, w)), even(min(sh, h))
    cx = even(min(max(0.0, x), max(0.0, sw - cw)))
    cy = even(min(max(0.0, y), max(0.0, sh - ch)))

    mx = int(W * 0.04)
    my = int(H * 0.05)
    corner = (hud_info or {}).get("minimap_corner")
    # Place PiP opposite top-corner HUD / minimap when known
    if corner == "top-right":
        pip_x, pip_y = mx, my
    else:
        pip_x, pip_y = max(mx, W - pip_w - mx), my

    graph = (
        f"[0:v]split=3[bg0][fg0][cam0];"
        f"[bg0]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        f"boxblur=24:2,eq=brightness=-0.12[bg1];"
        f"[fg0]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1[fg1];"
        f"[bg1][fg1]overlay=(W-w)/2:(H-h)/2[base];"
        f"[cam0]crop={cw}:{ch}:{cx}:{cy},scale={pip_w}:{pip_h}:flags=lanczos,setsar=1,"
        f"pad={pip_w + 4}:{pip_h + 4}:2:2:color=white@0.85[pip_cam];"
        f"[base][pip_cam]overlay={pip_x}:{pip_y},format=yuv420p[framed]"
    )
    return graph, None, (pip_x, pip_y, pip_w + 4, pip_h + 4)


def _framing_policy(mode_tag: str, cfg: dict | None = None) -> dict[str, float]:
    """Return context-sensitive framing thresholds adaptable by content category and config."""
    m = (mode_tag or "general").strip().lower()
    is_conv = m in ("podcast", "interview", "debate", "panel")
    is_wide_body = m in ("fitness", "sports", "stage", "music", "cooking", "vlog", "travel")
    return {
        "duo_max_pane_frac": float((cfg or {}).get("duo_max_pane_frac") or (0.50 if is_conv else 0.48)),
        "duo_max_overlap": float((cfg or {}).get("duo_max_overlap") or (0.26 if is_conv else 0.20)),
        "duo_min_sep": float((cfg or {}).get("duo_min_sep") or (0.24 if is_conv else 0.30)),
        "duo_min_cooccur": float((cfg or {}).get("duo_min_cooccur") or (0.35 if is_conv else 0.48)),
        "bg_size_ratio": float((cfg or {}).get("bg_size_ratio") or (0.40 if is_wide_body else 0.56)),
        "bg_mouth_min": float((cfg or {}).get("bg_mouth_min") or (0.22 if is_wide_body else 0.42)),
        "group_span_frac": float((cfg or {}).get("group_span_frac") or 0.78),
    }


def _duo_pane_dims(sw: int, sh: int, W: int, H: int, max_pane_frac: float = 0.48) -> tuple[int, int, int, int]:
    """Return (top_h, low_h, crop_w, crop_h) sized so side-by-side speakers do not overlap."""
    top = even(H * 0.5)
    low = H - top
    aim = W / top
    max_half_w = int(sw * max_pane_frac) if sw > sh else sw
    cw = even(min(max_half_w, sh * aim))
    ch = even(min(sh, cw / aim))
    return top, low, cw, ch


def _duo_panels_valid(
    t1: dict,
    t2: dict,
    sw: int,
    sh: int,
    dcw: int,
    dch: int,
    scale: float,
    max_overlap: float = 0.20,
    min_sep: float = 0.30,
) -> tuple[bool, dict]:
    """Verify two duo panels show distinct, non-overlapping subjects without duplicating the scene."""
    first, second = sorted((t1, t2), key=lambda t: t["box"][0])
    bx1, by1, bw1, bh1 = [v * scale for v in first["box"]]
    bx2, by2, bw2, bh2 = [v * scale for v in second["box"]]
    fcx1, fcy1 = bx1 + bw1 / 2, by1 + bh1 / 2
    fcx2, fcy2 = bx2 + bw2 / 2, by2 + bh2 / 2

    x1 = even(min(max(fcx1 - dcw / 2, 0), max(0, sw - dcw)))
    y1 = even(min(max(fcy1 - dch * 0.38, 0), max(0, sh - dch)))
    x2 = even(min(max(fcx2 - dcw / 2, 0), max(0, sw - dcw)))
    y2 = even(min(max(fcy2 - dch * 0.38, 0), max(0, sh - dch)))

    ox = max(0.0, min(x1 + dcw, x2 + dcw) - max(x1, x2))
    oy = max(0.0, min(y1 + dch, y2 + dch) - max(y1, y2))
    overlap_ratio = (ox * oy) / max(1.0, float(dcw * dch))
    in_p1 = (x1 <= fcx2 <= x1 + dcw) and (y1 <= fcy2 <= y1 + dch)
    in_p2 = (x2 <= fcx1 <= x2 + dcw) and (y2 <= fcy1 <= y2 + dch)
    sep = abs(float(first.get("cx", 0.0)) - float(second.get("cx", 0.0)))

    valid = (sep >= min_sep) and (overlap_ratio < max_overlap) and (not in_p1) and (not in_p2)
    diag = {
        "track_ids": [first.get("track_id"), second.get("track_id")],
        "overlap_ratio": round(overlap_ratio, 3),
        "mutual_inclusion": bool(in_p1 or in_p2),
        "separation": round(sep, 3),
        "valid_duo": valid,
    }
    return valid, diag


def duo_graph(cfg: dict, info: dict, t1: dict, t2: dict, scale: float) -> tuple[str, int]:
    """Dual-speaker split stack: Speaker 1 on top half, Speaker 2 on bottom half."""
    W, H = int(cfg["width"]), int(cfg["height"])
    sw, sh = info["width"], info["height"]
    top, low, cw, ch = _duo_pane_dims(sw, sh, W, H)

    def pane_xy(track: dict):
        bx, by, bw, bh = [v * scale for v in track["box"]]
        cx = min(max(bx + bw / 2 - cw / 2, 0), max(0, sw - cw))
        cy = min(max(by + bh / 2 - ch * 0.38, 0), max(0, sh - ch))
        return even(cx), even(cy)

    # Left speaker on top (or higher face on top)
    first, second = sorted((t1, t2), key=lambda t: t["box"][0])
    x1, y1 = pane_xy(first)
    x2, y2 = pane_xy(second)
    return (
        f"[0:v]split=2[p1][p2];"
        f"[p1]crop={cw}:{ch}:{x1}:{y1},scale={W}:{top}:flags=lanczos,setsar=1[s1];"
        f"[p2]crop={cw}:{ch}:{x2}:{y2},scale={W}:{low}:flags=lanczos,setsar=1[s2];"
        f"[s1][s2]vstack=inputs=2,format=yuv420p[framed]"
    ), top


def _track_centres(track: dict, n_frames: int, scale: float) -> np.ndarray:
    centre = np.full(n_frames, np.nan)
    for item in track["items"]:
        i, x, w = item[0], item[1], item[3]
        if i < n_frames:
            centre[i] = (x + w / 2) * scale
    known = np.where(~np.isnan(centre))[0]
    if not len(known):
        return np.full(n_frames, (track["box"][0] + track["box"][2] / 2) * scale)
    return np.interp(np.arange(n_frames), known, centre[known])


def crop_graph(
    cfg: dict,
    info: dict,
    tracks_list: list[dict],
    n_frames: int,
    scale: float,
) -> str:
    """Aspect-aware crop window following face, with active-speaker switching."""
    sw, sh = info["width"], info["height"]
    W, H = int(cfg["width"]), int(cfg["height"])
    cw = even(min(sw, sh * W / H))
    ch = even(min(sh, cw * H / W))
    limit = max(0, sw - cw)
    cy = 0
    if ch < sh and tracks_list:
        bx, by, bw, bh = [v * scale for v in tracks_list[0]["box"]]
        cy = even(min(max(0.0, by + bh * 0.5 - ch * 0.42), max(0.0, sh - ch)))

    if len(tracks_list) == 1 or not cfg.get("speaker_switch", True):
        centre = _track_centres(tracks_list[0], n_frames, scale)
        k = 5
        smooth = np.convolve(np.pad(centre, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
        xs = np.clip(smooth - cw / 2, 0, limit)
    else:
        # Active-speaker switching across top 2 faces using smoothed mouth motion
        cand = tracks_list[:2]
        centres = [_track_centres(t, n_frames, scale) for t in cand]
        motions = []
        win = max(3, SAMPLE_FPS * 2)
        kernel = np.ones(win) / win
        for t in cand:
            ms = t["mouth_series"]
            sm = np.convolve(np.pad(ms, win // 2, mode="edge"), kernel, mode="valid")[:n_frames]
            motions.append(sm)
        active = 0
        chosen_x = np.zeros(n_frames, dtype=np.float32)
        hold = 0
        for f in range(n_frames):
            other = 1 - active
            if hold >= SAMPLE_FPS * 2 and motions[other][f] > motions[active][f] * 1.25 + 0.5:
                active = other
                hold = 0
            else:
                hold += 1
            chosen_x[f] = np.clip(centres[active][f] - cw / 2, 0, limit)
        xs = chosen_x

    keys = [(0.0, float(xs[0]))]
    for i in range(SAMPLE_FPS, n_frames, SAMPLE_FPS):
        if abs(float(xs[i]) - keys[-1][1]) > 0.04 * sw:
            keys.append((i / SAMPLE_FPS, float(xs[i])))
    keys = keys[:40]
    expr = f"{keys[-1][1]:.1f}"
    for (t0, a), (t1, b) in reversed(list(zip(keys, keys[1:]))):
        span = max(t1 - t0, 0.05)
        expr = (
            f"if(lt(t,{t1:.2f}),{a:.1f}+({b - a:.1f})*"
            f"(1-cos(PI*min(1,(t-{t0:.2f})/{span:.2f})))/2,{expr})"
        )
    return (
        f"[0:v]crop={cw}:{ch}:x='{expr}':y={cy},"
        f"scale={W}:{H}:flags=lanczos,setsar=1,format=yuv420p[framed]"
    )


def punch_zoom_filter(
    in_label: str,
    out_label: str,
    spike_times: list[float],
    W: int,
    H: int,
    intensity: float = 0.08,
) -> str | None:
    """Create restrained reaction punch-in zoom bursts at `spike_times` (up to 6 bursts)."""
    if not spike_times:
        return None
    boost = min(0.14, max(0.03, float(intensity or 0.08)))
    terms = []
    for ts in spike_times[:6]:
        # 0.85s smooth half-sine pulse at spike peak
        terms.append(f"if(between(t,{ts:.2f},{ts + 0.85:.2f}),{boost:.3f}*sin(PI*(t-{ts:.2f})/0.85),0)")
    zoom_expr = "1+" + "+".join(terms)
    return (
        f"[{in_label}]scale=w='max({W},trunc(iw*({zoom_expr})/2)*2)':"
        f"h='max({H},trunc(ih*({zoom_expr})/2)*2)':eval=frame,"
        f"crop={W}:{H}:(iw-{W})/2:(ih-{H})/2[{out_label}]"
    )


def detect_shot_boundaries(frames: np.ndarray, fps: float = SAMPLE_FPS, min_shot_sec: float = 2.0) -> list[tuple[int, int]]:
    """Detect shot/scene cut boundaries across sampled BGR frames -> [(start_idx, end_idx)]."""
    n = len(frames)
    if n <= 1:
        return [(0, n)] if n == 1 else []
    gray = frames.astype(np.float32).mean(axis=3)
    diffs = np.abs(np.diff(gray, axis=0)).mean(axis=(1, 2))
    med = float(np.median(diffs))
    mad = float(np.median(np.abs(diffs - med)))
    thresh = max(22.0, med + 3.5 * max(mad, 1.5))
    min_gap = max(2, int(round(min_shot_sec * fps)))

    cuts = [0]
    for i, d in enumerate(diffs, 1):
        if float(d) >= thresh and (i - cuts[-1]) >= min_gap and (n - i) >= min_gap:
            cuts.append(i)
    cuts.append(n)
    return list(zip(cuts[:-1], cuts[1:]))


def _shot_tracks(
    all_tracks: list[dict],
    f0: int,
    f1: int,
    n_frames: int,
    policy: dict[str, float] | None = None,
) -> list[dict]:
    """Slice face tracks into [f0, f1), score active relevance, and filter background bystanders."""
    pol = policy or _framing_policy("general")
    span = max(1, f1 - f0)
    raw: list[dict] = []
    for t in all_tracks:
        sub_items = [it for it in t["items"] if f0 <= int(it[0]) < f1]
        if not sub_items:
            continue
        uniq_f = len({int(it[0]) for it in sub_items})
        pres = uniq_f / span
        if pres < 0.25:
            continue
        box = np.median(np.array([it[1:5] for it in sub_items]), axis=0)
        ms = t.get("mouth_series")
        mouth_act = float(np.mean(ms[f0:f1])) if ms is not None and len(ms) >= f1 else 0.0
        # Compute local shot size relative to sampled width (via cx/box ratio or track size)
        sz_ratio = float(t.get("size", 0.0))
        if t.get("box") and t["box"][2] > 0:
            sz_ratio = sz_ratio * (float(box[2]) / float(t["box"][2]))
        raw.append({
            **t,
            "box": tuple(float(v) for v in box),
            "shot_size": sz_ratio,
            "shot_presence": pres,
            "shot_mouth": mouth_act,
            "shot_items": sub_items,
        })
    if not raw:
        return []
    max_sz = max(x["shot_size"] for x in raw)
    out: list[dict] = []
    for x in raw:
        is_bg = (x["shot_size"] < pol["bg_size_ratio"] * max_sz and x["shot_mouth"] < pol["bg_mouth_min"]) or (
            x["shot_size"] < 0.032 and x["shot_mouth"] < 0.35
        )
        rel_score = x["shot_mouth"] * 2.5 + x["shot_size"] * 18.0 + x["shot_presence"] * 2.0
        if is_bg:
            rel_score *= 0.25
        out.append({
            **x,
            "is_background": is_bg,
            "score": rel_score,
        })
    out.sort(key=lambda x: -x["score"])
    return out


def _build_dynamic_scene_graph(
    cfg: dict,
    info: dict,
    shots: list[tuple[int, int]],
    all_tracks: list[dict],
    n_frames: int,
    length: float,
    scale: float,
    mode_tag: str,
) -> tuple[str, str, list[dict]] | None:
    """Build a shot-aware filtergraph switching cleanly between speaker crop, non-duplicate duo split, and wide blur."""
    if not shots or n_frames <= 0:
        return None
    pol = _framing_policy(mode_tag, cfg)
    W, H = int(cfg["width"]), int(cfg["height"])
    sw, sh = info["width"], info["height"]
    cw = even(min(sw, sh * W / H))
    ch = even(min(sh, cw * H / W))
    limit = max(0, sw - cw)
    top, low, dcw, dch = _duo_pane_dims(sw, sh, W, H, max_pane_frac=pol["duo_max_pane_frac"])

    plan_segs: list[dict] = []
    for f0, f1 in shots:
        t0 = round((f0 / max(1, n_frames)) * length, 3)
        t1 = round((f1 / max(1, n_frames)) * length, 3)
        if t1 - t0 < 0.2:
            continue
        st = _shot_tracks(all_tracks, f0, f1, n_frames, policy=pol)
        foreground = [x for x in st if not x["is_background"] and x["shot_size"] >= 0.035 and x["shot_presence"] >= 0.35]
        if not foreground and st:
            foreground = [x for x in st if x["shot_size"] >= 0.030 and x["shot_presence"] >= 0.40][:1]

        dup_diag: dict | None = None
        if len(foreground) >= 2:
            f_a, f_b = foreground[0], foreground[1]
            # Check if both foreground subjects fit cleanly inside one 9:16 group crop
            ax0 = f_a["box"][0] * scale
            ax1 = (f_a["box"][0] + f_a["box"][2]) * scale
            bx0 = f_b["box"][0] * scale
            bx1 = (f_b["box"][0] + f_b["box"][2]) * scale
            span_px = max(ax1, bx1) - min(ax0, bx0)
            if span_px <= cw * pol["group_span_frac"]:
                mid_x = (min(ax0, bx0) + max(ax1, bx1)) / 2
                mid_y = ((f_a["box"][1] + f_a["box"][3] * 0.5) + (f_b["box"][1] + f_b["box"][3] * 0.5)) * 0.5 * scale
                px = even(min(max(0.0, mid_x - cw / 2), limit))
                py = even(min(max(0.0, mid_y - ch * 0.38), max(0.0, sh - ch)))
                plan_segs.append({
                    "f0": f0, "f1": f1, "t0": t0, "t1": t1,
                    "kind": "crop", "x": px, "y": py, "tracks": [f_a, f_b],
                    "why": "Group portrait crop keeping two nearby speakers in frame",
                    "dup_check": None,
                })
                continue

            m0, m1 = f_a["shot_mouth"], f_b["shot_mouth"]
            frames_a = {int(it[0]) for it in f_a["shot_items"]}
            frames_b = {int(it[0]) for it in f_b["shot_items"]}
            co_occur = len(frames_a & frames_b) / max(1, min(len(frames_a), len(frames_b)))
            both_active = (co_occur >= pol["duo_min_cooccur"] and m0 >= 0.35 and m1 >= 0.35 and max(m0, m1) <= 1.55 * min(m0, m1))
            duo_ok, dup_diag = _duo_panels_valid(
                f_a, f_b, sw, sh, dcw, dch, scale,
                max_overlap=pol["duo_max_overlap"],
                min_sep=pol["duo_min_sep"],
            )
            if duo_ok and (both_active or (co_occur >= pol["duo_min_cooccur"] and mode_tag in ("interview", "podcast") and f_b["shot_presence"] >= 0.5)):
                plan_segs.append({
                    "f0": f0, "f1": f1, "t0": t0, "t1": t1,
                    "kind": "duo", "tracks": [f_a, f_b],
                    "why": "Non-overlapping dual-speaker split for simultaneous dialogue/reaction",
                    "dup_check": dup_diag,
                })
                continue

        if foreground:
            lead = foreground[0]
            bx, by, bw, bh = [v * scale for v in lead["box"]]
            px = even(min(max(0.0, bx + bw / 2 - cw / 2), limit))
            # Ensure face is not clipped at horizontal edges
            if bx < px + 0.08 * cw:
                px = even(max(0.0, bx - 0.12 * cw))
            elif bx + bw > px + 0.92 * cw:
                px = even(min(limit, bx + bw + 0.12 * cw - cw))
            py = even(min(max(0.0, by + bh * 0.5 - ch * 0.38), max(0.0, sh - ch)))
            why_txt = "Active speaker/reactor portrait crop"
            if dup_diag and not dup_diag["valid_duo"]:
                why_txt = "Single portrait crop (skipped duo to avoid duplicate/overlapping panels)"
            plan_segs.append({
                "f0": f0, "f1": f1, "t0": t0, "t1": t1,
                "kind": "crop", "x": px, "y": py, "tracks": [lead],
                "why": why_txt,
                "dup_check": dup_diag,
            })
        else:
            plan_segs.append({
                "f0": f0, "f1": f1, "t0": t0, "t1": t1,
                "kind": "blur", "tracks": [],
                "why": "Wide shot preserved where no clear foreground subject was found",
                "dup_check": None,
            })

    if not plan_segs:
        return None

    # Merge very short (< 1.5s) micro-segments into neighbor to avoid jarring rapid layout cuts
    i = 0
    while i < len(plan_segs) and len(plan_segs) > 1:
        if plan_segs[i]["t1"] - plan_segs[i]["t0"] < 1.5:
            if i > 0:
                plan_segs[i - 1]["f1"] = plan_segs[i]["f1"]
                plan_segs[i - 1]["t1"] = plan_segs[i]["t1"]
                plan_segs.pop(i)
                continue
            else:
                plan_segs[1]["f0"] = plan_segs[0]["f0"]
                plan_segs[1]["t0"] = plan_segs[0]["t0"]
                plan_segs.pop(0)
                continue
        i += 1

    # Merge adjacent segments of the same kind & nearly identical crop x
    merged: list[dict] = []
    for seg in plan_segs:
        if (
            merged
            and merged[-1]["kind"] == seg["kind"]
            and (seg["kind"] != "crop" or abs(merged[-1].get("x", 0) - seg.get("x", 0)) < 0.08 * sw)
        ):
            merged[-1]["f1"] = seg["f1"]
            merged[-1]["t1"] = seg["t1"]
        else:
            merged.append(seg)

    # If only 1 segment, let standard single-layout path handle smooth pan / duo / blur
    if len(merged) == 1:
        return None

    # Limit to max 5 segments to avoid rapid layout switching
    while len(merged) > 5:
        shortest_idx = min(range(len(merged)), key=lambda idx: merged[idx]["t1"] - merged[idx]["t0"])
        if shortest_idx > 0:
            merged[shortest_idx - 1]["f1"] = merged[shortest_idx]["f1"]
            merged[shortest_idx - 1]["t1"] = merged[shortest_idx]["t1"]
            merged.pop(shortest_idx)
        else:
            merged[1]["f0"] = merged[0]["f0"]
            merged[1]["t0"] = merged[0]["t0"]
            merged.pop(0)

    merged[0]["t0"] = 0.0
    merged[-1]["t1"] = round(length, 3)

    n_seg = len(merged)
    split_labels = "".join(f"[segsrc{i}]" for i in range(n_seg))
    parts = [f"[0:v]split={n_seg}{split_labels}"]
    concat_in = []
    for i, seg in enumerate(merged):
        t0, t1 = seg["t0"], seg["t1"]
        src_l = f"segsrc{i}"
        out_l = f"segv{i}"
        trim_prefix = f"[{src_l}]trim=start={t0:.3f}:end={t1:.3f},setpts=PTS-STARTPTS"
        if seg["kind"] == "crop":
            parts.append(
                f"{trim_prefix},crop={cw}:{ch}:{seg['x']}:{seg['y']},"
                f"scale={W}:{H}:flags=lanczos,setsar=1,format=yuv420p[{out_l}]"
            )
        elif seg["kind"] == "duo":
            t1_trk, t2_trk = sorted(seg["tracks"][:2], key=lambda t: t["box"][0])
            bx1, by1, bw1, bh1 = [v * scale for v in t1_trk["box"]]
            bx2, by2, bw2, bh2 = [v * scale for v in t2_trk["box"]]
            x1 = even(min(max(bx1 + bw1 / 2 - dcw / 2, 0), max(0, sw - dcw)))
            y1 = even(min(max(by1 + bh1 / 2 - dch * 0.38, 0), max(0, sh - dch)))
            x2 = even(min(max(bx2 + bw2 / 2 - dcw / 2, 0), max(0, sw - dcw)))
            y2 = even(min(max(by2 + bh2 / 2 - dch * 0.38, 0), max(0, sh - dch)))
            parts.append(
                f"{trim_prefix},split=2[d1_{i}][d2_{i}];"
                f"[d1_{i}]crop={dcw}:{dch}:{x1}:{y1},scale={W}:{top}:flags=lanczos,setsar=1[ds1_{i}];"
                f"[d2_{i}]crop={dcw}:{dch}:{x2}:{y2},scale={W}:{low}:flags=lanczos,setsar=1[ds2_{i}];"
                f"[ds1_{i}][ds2_{i}]vstack=inputs=2,format=yuv420p[{out_l}]"
            )
        else:
            parts.append(
                f"{trim_prefix},split=2[bbg{i}][bfg{i}];"
                f"[bbg{i}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
                f"boxblur=24:2,eq=brightness=-0.10[bbg_o{i}];"
                f"[bfg{i}]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1[bfg_o{i}];"
                f"[bbg_o{i}][bfg_o{i}]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[{out_l}]"
            )
        concat_in.append(f"[{out_l}]")

    parts.append(f"{''.join(concat_in)}concat=n={n_seg}:v=1:a=0,format=yuv420p[framed]")
    shot_summary = [
        {
            "t0": s["t0"],
            "t1": s["t1"],
            "kind": s["kind"],
            "why": s["why"],
            "track_ids": [t.get("track_id") for t in s.get("tracks", [])],
            "dup_check": s.get("dup_check"),
        }
        for s in merged
    ]
    return ";".join(parts), "dynamic_split", shot_summary


def _map_hud_rects_pip_blur(
    hud_info: dict | None,
    sw: int,
    sh: int,
    W: int,
    H: int,
) -> tuple[list[tuple[int, int, int, int]], tuple[int, int, int, int]]:
    fg_scale = min(W / max(1, sw), H / max(1, sh))
    fg_w = max(1, int(round(sw * fg_scale)))
    fg_h = max(1, int(round(sh * fg_scale)))
    fg_x = (W - fg_w) // 2
    fg_y = (H - fg_h) // 2
    mapped: list[tuple[int, int, int, int]] = []
    for _name, rx, ry, rw, rh in (hud_info or {}).get("hud_rects") or []:
        mapped.append((
            fg_x + int(rx * fg_w),
            fg_y + int(ry * fg_h),
            max(8, int(rw * fg_w)),
            max(8, int(rh * fg_h)),
        ))
    return mapped, (fg_x, fg_y, fg_w, fg_h)


def _saliency_crop_graph(frames: list, cfg: dict, info: dict) -> tuple[str, float] | None:
    """Return a portrait crop filtergraph focused on the dominant motion/edge region if concentrated."""
    if frames is None or len(frames) < 2:
        return None
    sw, sh = int(info.get("width") or 0), int(info.get("height") or 0)
    W, H = int(cfg["width"]), int(cfg["height"])
    if sw <= 0 or sh <= 0 or W <= 0 or H <= 0 or W > H:
        return None
    cw = even(min(sw, max(2, int(sh * W / H))))
    if cw >= int(sw * 0.94):
        return None

    fh, fw = frames[0].shape[:2]
    if fw < 8 or fh < 8:
        return None
    win_w = max(4, min(fw, int(round(fw * (cw / sw)))))
    mot_x = np.zeros(fw, dtype=np.float64)
    edg_x = np.zeros(fw, dtype=np.float64)
    prev_g = frames[0].mean(axis=2, dtype=np.float32) if frames[0].ndim == 3 else frames[0].astype(np.float32)
    for fr in frames[1:]:
        cur_g = fr.mean(axis=2, dtype=np.float32) if fr.ndim == 3 else fr.astype(np.float32)
        mot_x += np.abs(cur_g - prev_g).mean(axis=0)
        dx = np.abs(np.diff(cur_g, axis=1, prepend=cur_g[:, :1])).mean(axis=0)
        dy = np.abs(np.diff(cur_g, axis=0, prepend=cur_g[:1, :])).mean(axis=0)
        edg_x += (dx + dy) * 0.5
        prev_g = cur_g

    # Subtract camera-shake/static background floor so foreground subject motion stands out
    mot_fg = np.maximum(0.0, mot_x - np.percentile(mot_x, 20))
    energy_x = mot_fg if float(mot_fg.sum()) > 1e-3 else (0.65 * mot_x + 0.35 * edg_x)

    total_e = float(energy_x.sum())
    if total_e <= 1e-6:
        return None
    csum = np.concatenate(([0.0], np.cumsum(energy_x)))
    win_sums = csum[win_w:] - csum[:-win_w]
    best_x0 = int(np.argmax(win_sums))
    best_ratio = float(win_sums[best_x0] / total_e)
    if best_ratio < 0.54:
        return None

    cx = (best_x0 + win_w / 2.0) / fw * sw
    x0 = even(max(0, min(sw - cw, int(round(cx - cw / 2.0)))))
    graph = f"[0:v]crop={cw}:{sh}:{x0}:0,scale={W}:{H}:flags=lanczos,setsar=1,format=yuv420p[framed]"
    return graph, best_ratio


def plan(
    part,
    start: float,
    length: float,
    info: dict,
    cfg: dict,
    memory: dict,
    forced_cam: tuple[float, float, float, float] | None = None,
) -> tuple[str, str, int | None]:
    """Select framing layout for one clip -> (filtergraph [0:v]->[framed], look_name, seam_y)."""
    want = str(cfg.get("layout") or "auto")
    preset_key = str(cfg.get("game_preset") or "").strip().lower()
    sw, sh = info["width"], info["height"]
    W, H = int(cfg["width"]), int(cfg["height"])
    mode_tag = str(cfg.get("profile_mode") or cfg.get("mode") or "").lower()
    if want == "auto" and not (W > H):
        if mode_tag in ("educational", "tutorial", "webinar", "presentation"):
            # Preserve slides, code, and written information cleanly
            want = "blur"
        elif cfg.get("preserve_full_frame") and mode_tag not in (
            "fitness", "cooking", "product_review", "travel", "vlog"
        ):
            want = "blur"
        elif preset_key in GAME_LAYOUT_PRESETS and cfg.get("preserve_hud", True):
            # Honor explicit game layout defaults when auto-selecting framing
            want = str(GAME_LAYOUT_PRESETS[preset_key].get("default_layout") or "auto")
    memory["_last_avoid_rects"] = []
    memory["_last_layout_meta"] = {"face_rects": [], "hud_rects": [], "gameplay_rect": None, "look": want}

    def _finish(graph: str, look_name: str, seam_val: int | None, face_rects=None, hud_rects=None, gameplay_rect=None):
        f_rects = list(face_rects or [])
        h_rects = list(hud_rects or [])
        memory["_last_avoid_rects"] = f_rects + h_rects
        memory["_last_layout_meta"] = {
            "look": look_name,
            "seam": seam_val,
            "face_rects": f_rects,
            "hud_rects": h_rects,
            "gameplay_rect": gameplay_rect,
        }
        return graph, look_name, seam_val

    # Landscape 16:9 output passes through scaled cleanly
    if W > H and want == "auto":
        return _finish(
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,format=yuv420p[framed]",
            "landscape",
            None,
        )

    if want == "blur":
        hud_fit, fg_rect = _map_hud_rects_pip_blur(
            detect_hud_zones(np.zeros((0,), np.uint8), game_preset=preset_key or None) if preset_key and cfg.get("preserve_hud", True) else None,
            sw, sh, W, H,
        )
        return _finish(blur_graph(cfg, info), "blur", None, hud_rects=hud_fit, gameplay_rect=fg_rect)

    if forced_cam:
        x, y, w, h = forced_cam
        cam = (x * sw, y * sh, w * sw, h * sh) if max(forced_cam) <= 1.0 else forced_cam
        hud_preset = GAME_LAYOUT_PRESETS.get(preset_key) if preset_key and cfg.get("preserve_hud", True) else None
        if want == "pip":
            g, seam, pip_box = pip_graph(cfg, info, cam, hud_info=hud_preset)
            hud_fit, fg_rect = _map_hud_rects_pip_blur(hud_preset, sw, sh, W, H)
            return _finish(g, "pip", seam, face_rects=[pip_box], hud_rects=hud_fit, gameplay_rect=fg_rect)
        if want == "stack_bottom":
            g, seam = stack_bottom_graph(cfg, info, cam, hud_info=hud_preset)
            return _finish(g, "stack_bottom", seam, face_rects=[(0, seam + 55, W, max(1, H - seam - 55))])
        g, seam = stack_graph(cfg, info, cam, hud_info=hud_preset)
        return _finish(g, "stack", seam, face_rects=[(0, 0, W, max(1, seam - 55))])

    frames, scale = sample(part, start, length, info)
    hud_info = detect_hud_zones(frames, game_preset=preset_key or None) if cfg.get("preserve_hud", True) else {}
    memory["_last_hud"] = hud_info
    hud_fit, fg_rect = _map_hud_rects_pip_blur(hud_info, sw, sh, W, H)
    found = tracks(faces(frames), frames)
    live = [t for t in found if t["alive"] and t["presence"] >= 0.26]
    big = [t for t in live if t["size"] >= cfg["big_face"]]

    is_cam_overlay_mode = want in ("stack", "stack_bottom", "pip") or mode_tag in ("gaming", "livestream", "reaction")

    # Shot-aware dynamic framing for multi-shot conversational, panel, talent-show, interview, and comedy clips
    if want in ("auto", "crop") and not is_cam_overlay_mode and found and len(frames) >= 6:
        shots = detect_shot_boundaries(frames)
        if len(shots) >= 2:
            dyn = _build_dynamic_scene_graph(cfg, info, shots, found, len(frames), length, scale, mode_tag)
            if dyn is not None:
                d_graph, d_look, shot_plan = dyn
                kinds_str = " -> ".join(s["kind"] for s in shot_plan)
                memory["_framing_reason"] = f"scene-aware dynamic switching across {len(shot_plan)} shots ({kinds_str})"
                say(f"  look: {d_look} ({len(shot_plan)} shots: {kinds_str})")
                res = _finish(
                    d_graph,
                    d_look,
                    None,
                    face_rects=[(int(W * 0.24), int(H * 0.16), int(W * 0.52), int(H * 0.34))],
                )
                memory["_last_layout_meta"]["shot_plan"] = shot_plan
                memory["_last_layout_meta"]["framing_reason"] = memory["_framing_reason"]
                return res

    if want == "duo" and len(live) >= 2:
        memory["_framing_reason"] = "explicit dual-speaker split layout"
        say("  look: duo (split-screen speakers)")
        g, seam = duo_graph(cfg, info, live[0], live[1], scale)
        duo_faces = [(int(W * 0.2), int(H * 0.12), int(W * 0.6), int(H * 0.24)), (int(W * 0.2), int(H * 0.62), int(W * 0.6), int(H * 0.24))]
        return _finish(g, "duo", seam, face_rects=duo_faces)
    if want == "duo":
        want = "crop" if (live and live[0]["presence"] >= 0.45 and live[0]["size"] >= 0.045) else "blur"

    if want == "auto" and len(big) >= 2:
        pol = _framing_policy(mode_tag, cfg)
        _, _, dcw, dch = _duo_pane_dims(sw, sh, W, H, max_pane_frac=pol["duo_max_pane_frac"])
        duo_ok, dup_diag = _duo_panels_valid(
            big[0], big[1], sw, sh, dcw, dch, scale,
            max_overlap=pol["duo_max_overlap"],
            min_sep=pol["duo_min_sep"],
        )
        memory["_last_layout_meta"]["duplicate_panel_checks"] = dup_diag
        if duo_ok and big[0]["presence"] >= 0.45 and big[1]["presence"] >= 0.45:
            memory["_framing_reason"] = "two distinct non-overlapping speakers side-by-side"
            say("  look: duo (two distinct speakers side-by-side)")
            g, seam = duo_graph(cfg, info, big[0], big[1], scale)
            duo_faces = [(int(W * 0.2), int(H * 0.12), int(W * 0.6), int(H * 0.24)), (int(W * 0.2), int(H * 0.62), int(W * 0.6), int(H * 0.24))]
            return _finish(g, "duo", seam, face_rects=duo_faces)
        if cfg.get("speaker_switch", True) and big[0]["presence"] >= 0.4:
            memory["_framing_reason"] = "active-speaker portrait crop across multiple faces"
            say("  look: crop (active-speaker tracking)")
            return _finish(crop_graph(cfg, info, big, len(frames), scale), "crop", None, face_rects=[(int(W * 0.24), int(H * 0.16), int(W * 0.52), int(H * 0.34))])
        memory["_framing_reason"] = "wide blur fallback: multiple faces with low individual presence"
        say("  look: blur (multiple faces on screen)")
        return _finish(blur_graph(cfg, info), "blur", None, hud_rects=hud_fit, gameplay_rect=fg_rect)

    if want in ("auto", "crop") and big:
        if big[0]["presence"] >= 0.5:
            memory["_framing_reason"] = f"portrait speaker crop (presence={big[0]['presence']:.2f}, size={big[0]['size']:.3f})"
            say("  look: crop (follows the face)")
            return _finish(crop_graph(cfg, info, big, len(frames), scale), "crop", None, face_rects=[(int(W * 0.24), int(H * 0.16), int(W * 0.52), int(H * 0.34))])

    if want in ("auto", "crop") and live and not is_cam_overlay_mode:
        min_pres = 0.26 if (want == "crop" or mode_tag in ("comedy", "podcast", "storytelling", "vlog", "interview", "general")) else 0.40
        min_sz = 0.024 if (want == "crop" or mode_tag in ("comedy", "podcast", "storytelling", "vlog", "interview", "general")) else 0.042
        steady = [t for t in live if t["presence"] >= min_pres and t["size"] >= min_sz]
        if steady:
            memory["_framing_reason"] = f"portrait subject crop (presence={steady[0]['presence']:.2f}, size={steady[0]['size']:.3f})"
            say("  look: crop (follows camera subject)")
            return _finish(crop_graph(cfg, info, steady, len(frames), scale), "crop", None, face_rects=[(int(W * 0.24), int(H * 0.16), int(W * 0.52), int(H * 0.34))])
        memory["_framing_reason"] = f"fallback to blur: subject track below threshold (top presence={live[0]['presence']:.2f}, size={live[0]['size']:.3f})"
        say("  look: blur (wide framing preserves scene)")
        return _finish(blur_graph(cfg, info), "blur", None, hud_rects=hud_fit, gameplay_rect=fg_rect)

    small = [t for t in live if t["size"] < cfg["big_face"]]
    if small and (want in ("stack", "stack_bottom", "pip") or (want == "auto" and is_cam_overlay_mode)):
        t = small[0]
        if len([s for s in small if s["presence"] >= 0.5]) > 2 and want == "auto":
            say("  look: blur (several small faces, likely thumbnails)")
            return _finish(blur_graph(cfg, info), "blur", None, hud_rects=hud_fit, gameplay_rect=fg_rect)
        box, how = cam_box(frames, t["box"])
        cam = tuple(v * scale for v in box)
        mem = memory.get("cam")
        if how == "face size" and mem and _inside(t["box"], mem, scale):
            cam, how = tuple(mem), "stream cam memory"
        elif how == "overlay edges":
            memory["cam"] = list(cam)
        if want == "pip":
            say(f"  look: pip, facecam {int(cam[2])}x{int(cam[3])} over full-width gameplay ({how})")
            g, seam, pip_box = pip_graph(cfg, info, cam, hud_info=hud_info)
            return _finish(g, "pip", seam, face_rects=[pip_box], hud_rects=hud_fit, gameplay_rect=fg_rect)
        if want == "stack_bottom":
            say(f"  look: stack_bottom, facecam {int(cam[2])}x{int(cam[3])} below gameplay ({how})")
            g, seam = stack_bottom_graph(cfg, info, cam, hud_info=hud_info)
            return _finish(g, "stack_bottom", seam, face_rects=[(0, seam + 55, W, max(1, H - seam - 55))])
        say(
            f"  look: stack, facecam {int(cam[2])}x{int(cam[3])} at {int(cam[0])},{int(cam[1])} ({how})"
        )
        g, seam = stack_graph(cfg, info, cam, hud_info=hud_info)
        return _finish(g, "stack", seam, face_rects=[(0, 0, W, max(1, seam - 55))])

    if want == "pip":
        # Full-width gameplay with top-right webcam inset fallback if no small face detected
        cam = (sw * 0.72, 0.0, sw * 0.28, sh * 0.28)
        g, seam, pip_box = pip_graph(cfg, info, cam, hud_info=hud_info)
        return _finish(g, "pip", seam, face_rects=[pip_box], hud_rects=hud_fit, gameplay_rect=fg_rect)

    mem = memory.get("cam")
    if mem and want == "auto" and any(_inside(t["box"], mem, scale) for t in found):
        say("  look: stack (using remembered facecam spot)")
        g, seam = stack_graph(cfg, info, tuple(mem), hud_info=hud_info)
        return _finish(g, "stack", seam, face_rects=[(0, 0, W, max(1, seam - 55))])

    if want in ("auto", "crop") and not (W > H):
        sal = _saliency_crop_graph(frames, cfg, info)
        if sal is not None:
            s_graph, s_ratio = sal
            memory["_framing_reason"] = f"motion/saliency-focused portrait crop ({s_ratio:.0%} activity in frame)"
            say(f"  look: crop (motion/saliency focus: {s_ratio:.0%})")
            res = _finish(s_graph, "crop", None)
            memory["_last_layout_meta"]["framing_reason"] = memory["_framing_reason"]
            return res

    say("  look: blur (no facecam detected)")
    return _finish(blur_graph(cfg, info), "blur", None, hud_rects=hud_fit, gameplay_rect=fg_rect)


def _inside(face_box, cam, scale: float) -> bool:
    x, y, w, h = face_box
    cx, cy = (x + w / 2) * scale, (y + h / 2) * scale
    return cam[0] <= cx <= cam[0] + cam[2] and cam[1] <= cy <= cam[1] + cam[3]
