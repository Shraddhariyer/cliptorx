"""Security tests: SSRF URL checks, upload validation, CLI flag injection, path traversal, and Origin CSRF."""

import pytest

from cliptorx import security
from cliptorx.common import Problem


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:8080/secret",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/video.mp4",
        "http://192.168.1.10/stream",
        "file:///etc/passwd",
        "ftp://example.com/file.mp4",
        "--exec=calc.exe",
        "https://video.internal/stream",
    ],
)
def test_validate_remote_url_blocks_ssrf_and_bad_schemes(bad_url):
    with pytest.raises(Problem):
        security.validate_remote_url(bad_url, resolve_dns=False)


def test_validate_remote_url_accepts_public_https():
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert security.validate_remote_url(url, resolve_dns=False) == url


def test_sanitize_upload_filename_prevents_traversal_and_bad_exts():
    assert security.sanitize_upload_filename("../../evil/clip test.mp4") == "clip_test.mp4"
    with pytest.raises(Problem):
        security.sanitize_upload_filename("shell.exe")
    with pytest.raises(Problem):
        security.sanitize_upload_filename("script.py")


def test_validate_safe_id_and_cli_value():
    assert security.validate_safe_id("01_clip-name.mp4") == "01_clip-name.mp4"
    with pytest.raises(Problem):
        security.validate_safe_id("../escape")
    with pytest.raises(Problem):
        security.validate_cli_value("-o malicious")


def test_safe_child_blocks_traversal(tmp_path):
    base = tmp_path / "ws"
    base.mkdir()
    assert security.safe_child(base, "sub", "file.txt") == (base / "sub" / "file.txt").resolve()
    with pytest.raises(Problem):
        security.safe_child(base, "..", "outside.txt")


def test_origin_csrf_guard():
    assert security.is_allowed_origin(None, "127.0.0.1:8765") is True
    assert security.is_allowed_origin("http://127.0.0.1:8765", "127.0.0.1:8765") is True
    assert security.is_allowed_origin("http://localhost:8765", "127.0.0.1:8765") is True
    assert security.is_allowed_origin("https://evil.example.com", "127.0.0.1:8765") is False


def test_source_has_no_shell_true_or_hardcoded_private_paths():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for sub in ("src", "website", "docs", "scripts"):
        for f in (root / sub).rglob("*"):
            if not f.is_file() or f.suffix.lower() not in (".py", ".html", ".css", ".js", ".md"):
                continue
            txt = f.read_text(encoding="utf-8", errors="ignore")
            if f.suffix.lower() in (".py", ".js"):
                assert "shell=True" not in txt, f"forbidden shell=True in {f}"
            assert "<user-home>" not in txt and "<user-home>" not in txt, f"private path leak in {f}"
            assert "<workspace>" not in txt and "<workspace>" not in txt, f"workspace path leak in {f}"
