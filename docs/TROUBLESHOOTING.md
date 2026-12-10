# Troubleshooting Guide

## 1. Python Version & Virtual Environment Issues
- **Supported Python versions:** Python **3.10 through 3.14** (`requires-python = ">=3.10,<3.15"`). Verified in CI and live inference on Python 3.14.4 (`faster-whisper==1.2.1`, `ctranslate2==4.9.2`, `onnxruntime==1.32.0`, `pydantic==2.14.4`).
- Use the automated installer whenever possible:
  - Windows: `powershell -ExecutionPolicy Bypass -File .\install.ps1`
  - Linux/macOS: `bash ./install.sh`

## 2. Missing FFmpeg or Deno
- Check installed tools first: `cliptorx doctor --json`
- Install FFmpeg:
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Ubuntu/Debian: `sudo apt update && sudo apt install -y ffmpeg`
- YouTube extraction via `yt-dlp` often requires a JavaScript runtime (`deno` or `node`):
  - Windows: `winget install DenoLand.Deno`
  - macOS: `brew install deno`

## 3. Face Detection / OpenCV Notes
- `cliptorx setup` downloads `face_yunet.onnx` into `~/Cliptorx/.models/` for accurate landmark + mouth-motion detection.
- If running offline before `face_yunet.onnx` is cached, `frame.py` automatically checks for Haar cascade fallback or falls back safely to center/motion framing without crashing (even on `opencv-python-headless` builds without `CascadeClassifier`).

## 4. Slow CPU Transcription or Memory Limits
- Run `cliptorx doctor --json` to inspect `hardware.recommended`.
- On CPU-only systems (< 8 GB RAM), switch to `--scan-model tiny --caption-model base`.
- On NVIDIA CUDA systems, verify `nvidia-smi` and CUDA drivers if `doctor` reports `cuda_devices: 0`.
- For hardware-accelerated H.264 encoding (`h264_nvenc`, `h264_qsv`, `h264_videotoolbox`, `h264_mf`), add `--fast`.

## 5. Hinglish or Regional Indic Subtitles
- Pass `--language hinglish` so Faster-Whisper captures Hindi/English mixed acoustics and renders readable Romanized captions instead of broken Devanagari fallback boxes.
- Pass `--dual-subs` to display native/romanized lines alongside translated English subtitles.
- Add creator names and game terms in `~/Cliptorx/settings.json` under `"vocabulary"` and `"glossary"`.

## 6. Windows Console Encoding / Sandbox Paths
- Set `CLIPTORX_HOME=D:\CliptorxWorkspace` if your user profile directory has restricted permissions or limited C: disk space.
- If non-ASCII characters fail in older Windows terminals, set `PYTHONIOENCODING=utf-8`.
