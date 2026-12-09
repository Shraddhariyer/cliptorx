"""Smart framing and multi-speaker tracking: stack, crop (with active-speaker switching), duo, blur, and punch zoom."""

from __future__ import annotations

import subprocess

import numpy as np

from .common import even, model_path, say

SAMPLE_W = 640
SAMPLE_FPS = 2
MAX_SAMPLES = 90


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
    model = model_path("face_yunet.onnx")
    out = []
    used_yunet = False
    if model.exists() and hasattr(cv2, "FaceDetectorYN"):
        try:
            det = cv2.FaceDetectorYN.create(str(model), "", (w, h), 0.65, 0.3, 50)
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

    if not used_yunet:
        cascade_cls = getattr(cv2, "CascadeClassifier", None) or (
            getattr(cv2.objdetect, "CascadeClassifier", None) if hasattr(cv2, "objdetect") else None
        )
        haar_dir = getattr(getattr(cv2, "data", None), "haarcascades", "")
        if cascade_cls is not None and haar_dir:
            try:
                cascade = cascade_cls(haar_dir + "haarcascade_frontalface_default.xml")
                if not cascade.empty():
                    for i, f in enumerate(frames):
                        gray = cv2.equalizeHist(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY))
                        for x, y, fw, fh in cascade.detectMultiScale(gray, 1.1, 5, minSize=(14, 14)):
                            mouth = (float(x + 0.2 * fw), float(y + 0.62 * fh), float(0.6 * fw), float(0.28 * fh))
                            out.append((i, float(x), float(y), float(fw), float(fh), mouth))
            except Exception:
                pass
    return out


def tracks(dets: list, frames: np.ndarray) -> list[dict]:
    """Cluster frame detections into spatial face tracks with alive + mouth_activity stats."""
    if not dets:
        return []
    n, h, w = len(frames), frames.shape[1], frames.shape[2]
    groups: list[dict] = []
    for d in sorted(dets, key=lambda x: (x[0], x[1], x[2])):
        cx, cy = d[1] + d[3] / 2, d[2] + d[4] / 2
        for g in groups:
            if abs(cx - g["cx"]) < 0.08 * w and abs(cy - g["cy"]) < 0.12 * h:
                g["items"].append(d)
                k = len(g["items"])
                g["cx"] += (cx - g["cx"]) / k
                g["cy"] += (cy - g["cy"]) / k
                break
        else:
            groups.append({"cx": cx, "cy": cy, "items": [d]})

    gray = frames.mean(axis=3)
    out: list[dict] = []
    for g in groups:
        idx = sorted({d[0] for d in g["items"]})
        box = np.median(np.array([d[1:5] for d in g["items"]]), axis=0)
        x, y, bw, bh = [int(v) for v in box]
        patch = gray[:, max(0, y):y + max(2, bh), max(0, x):x + max(2, bw)]
        motion = float(np.abs(np.diff(patch, axis=0)).mean()) if len(patch) > 1 else 0.0

        # Estimate per-frame mouth motion for active-speaker detection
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
                    mouth_series[1:] = diffs

        out.append({
            "box": tuple(float(v) for v in box),
            "presence": len(idx) / max(1, n),
            "size": float(box[2] / w),
            "alive": motion > 1.2,
            "items": g["items"],
            "mouth_series": mouth_series,
            "cx": float((box[0] + box[2] / 2) / w),
        })
    return sorted(out, key=lambda t: -t["presence"])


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
        f"[bg0]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
        f"boxblur=24:2,eq=brightness=-0.10[bg1];"
        f"[fg0]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1[fg1];"
        f"[bg1][fg1]overlay=(W-w)/2:(H-h)/2,format=yuv420p[framed]"
    )


def stack_graph(cfg: dict, info: dict, cam: tuple[float, float, float, float]) -> tuple[str, int]:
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
    gx = (sw - gw) / 2
    if gx < x + w and gx + gw > x:
        if x + w / 2 < sw / 2:
            gx = min(sw - gw, gx + min(x + w - gx, 0.5 * (sw - gw - gx)))
        else:
            gx = max(0.0, gx - min(gx + gw - x, 0.5 * gx))
    return (
        f"[0:v]split=2[c0][g0];"
        f"[c0]crop={even(cw)}:{even(ch)}:{even(cx)}:{even(cy)},"
        f"scale={W}:{top}:flags=lanczos,setsar=1[c1];"
        f"[g0]crop={even(gw)}:{even(sh)}:{even(gx)}:0,"
        f"scale={W}:{low}:flags=lanczos,setsar=1[g1];"
        f"[c1][g1]vstack=inputs=2,format=yuv420p[framed]"
    ), top


def duo_graph(cfg: dict, info: dict, t1: dict, t2: dict, scale: float) -> tuple[str, int]:
    """Dual-speaker split stack: Speaker 1 on top half, Speaker 2 on bottom half."""
    W, H = int(cfg["width"]), int(cfg["height"])
    top = even(H * 0.5)
    low = H - top
    sw, sh = info["width"], info["height"]
    aim = W / top
    cw = even(min(sw, sh * aim))
    ch = even(min(sh, cw / aim))

    def pane_xy(track: dict):
        bx, by, bw, bh = [v * scale for v in track["box"]]
        cx = min(max(bx + bw / 2 - cw / 2, 0), max(0, sw - cw))
        cy = min(max(by + bh / 2 - ch * 0.42, 0), max(0, sh - ch))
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
        f"[{in_label}]scale=w='trunc(iw*({zoom_expr})/2)*2':h='-2':eval=frame,"
        f"crop={W}:{H}:(iw-{W})/2:(ih-{H})/2[{out_label}]"
    )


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
    sw, sh = info["width"], info["height"]
    W, H = int(cfg["width"]), int(cfg["height"])

    # Landscape 16:9 output passes through scaled cleanly
    if W > H and want == "auto":
        return f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,format=yuv420p[framed]", "landscape", None

    if want == "blur":
        return blur_graph(cfg, info), "blur", None

    if forced_cam:
        x, y, w, h = forced_cam
        cam = (x * sw, y * sh, w * sw, h * sh) if max(forced_cam) <= 1.0 else forced_cam
        g, seam = stack_graph(cfg, info, cam)
        return g, "stack", seam

    frames, scale = sample(part, start, length, info)
    found = tracks(faces(frames), frames)
    live = [t for t in found if t["alive"] and t["presence"] >= 0.3]
    big = [t for t in live if t["size"] >= cfg["big_face"]]

    if want == "duo" and len(live) >= 2:
        say("  look: duo (split-screen speakers)")
        g, seam = duo_graph(cfg, info, live[0], live[1], scale)
        return g, "duo", seam

    if want == "auto" and len(big) >= 2:
        if abs(big[0]["cx"] - big[1]["cx"]) >= 0.25 and big[0]["presence"] >= 0.45 and big[1]["presence"] >= 0.45:
            say("  look: duo (two steady speakers side-by-side)")
            g, seam = duo_graph(cfg, info, big[0], big[1], scale)
            return g, "duo", seam
        if cfg.get("speaker_switch", True) and big[0]["presence"] >= 0.4:
            say("  look: crop (active-speaker tracking)")
            return crop_graph(cfg, info, big, len(frames), scale), "crop", None
        say("  look: blur (multiple faces on screen)")
        return blur_graph(cfg, info), "blur", None

    if want in ("auto", "crop") and big:
        if big[0]["presence"] >= 0.5:
            say("  look: crop (follows the face)")
            return crop_graph(cfg, info, big, len(frames), scale), "crop", None

    small = [t for t in live if t["size"] < cfg["big_face"]]
    if small and want in ("auto", "stack"):
        t = small[0]
        if len([s for s in small if s["presence"] >= 0.5]) > 2 and want == "auto":
            say("  look: blur (several small faces, likely thumbnails)")
            return blur_graph(cfg, info), "blur", None
        box, how = cam_box(frames, t["box"])
        cam = tuple(v * scale for v in box)
        mem = memory.get("cam")
        if how == "face size" and mem and _inside(t["box"], mem, scale):
            cam, how = tuple(mem), "stream cam memory"
        elif how == "overlay edges":
            memory["cam"] = list(cam)
        say(
            f"  look: stack, facecam {int(cam[2])}x{int(cam[3])} at {int(cam[0])},{int(cam[1])} ({how})"
        )
        g, seam = stack_graph(cfg, info, cam)
        return g, "stack", seam

    mem = memory.get("cam")
    if mem and want == "auto" and any(_inside(t["box"], mem, scale) for t in found):
        say("  look: stack (using remembered facecam spot)")
        g, seam = stack_graph(cfg, info, tuple(mem))
        return g, "stack", seam

    say("  look: blur (no facecam detected)")
    return blur_graph(cfg, info), "blur", None


def _inside(face_box, cam, scale: float) -> bool:
    x, y, w, h = face_box
    cx, cy = (x + w / 2) * scale, (y + h / 2) * scale
    return cam[0] <= cx <= cam[0] + cam[2] and cam[1] <= cy <= cam[1] + cam[3]
