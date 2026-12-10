"""Security validation helpers: SSRF protection, safe filenames, CLI argument guards, and path safety."""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse
from pathlib import Path

from .common import Problem

ALLOWED_MEDIA_EXTS = {
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".flv", ".ts", ".m4v",
    ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac",
}

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata",
}


def _is_unsafe_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_remote_url(url: str, resolve_dns: bool = True) -> str:
    """Validate that a remote media URL uses http(s) and does not target private/loopback/metadata hosts."""
    raw = str(url or "").strip()
    if not raw or any(ord(c) < 32 for c in raw):
        raise Problem("invalid URL: empty or contains control characters")
    if raw.startswith("-"):
        raise Problem("invalid URL: cannot start with '-'")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        raise Problem(f"unsupported URL scheme '{parsed.scheme}': only http and https are allowed")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise Problem("invalid URL: missing hostname")
    if host in _BLOCKED_HOSTNAMES or host.endswith((".local", ".internal", ".localhost")):
        raise Problem(f"blocked private/internal hostname '{host}'")

    # Check literal IP first
    try:
        ip_literal = ipaddress.ip_address(host.strip("[]"))
        if _is_unsafe_ip(ip_literal):
            raise Problem(f"blocked non-public IP address '{ip_literal}'")
        return raw
    except ValueError:
        pass

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
            for info in infos:
                addr = info[4][0].split("%", 1)[0]
                try:
                    ip_obj = ipaddress.ip_address(addr)
                    if _is_unsafe_ip(ip_obj):
                        raise Problem(f"blocked URL resolving to non-public IP '{ip_obj}'")
                except ValueError:
                    continue
        except socket.gaierror:
            # Offline/sandbox environments cannot resolve DNS; literal/hostname checks still enforced
            pass
    return raw


def validate_safe_id(value: str, label: str = "identifier") -> str:
    text = str(value or "").strip()
    if not SAFE_ID_RE.match(text) or ".." in text:
        raise Problem(f"invalid {label}: '{text}'")
    return text


def sanitize_upload_filename(filename: str | None, allowed_exts: set[str] | None = None) -> str:
    """Strip directory traversal and enforce safe filename & allowed media extension."""
    raw = str(filename or "").replace("\x00", "").strip()
    name = Path(raw).name
    if not name or name in (".", ".."):
        raise Problem("invalid upload filename")
    ext = Path(name).suffix.lower()
    allowed = allowed_exts if allowed_exts is not None else ALLOWED_MEDIA_EXTS
    if ext not in allowed:
        raise Problem(f"unsupported file extension '{ext}'. Allowed: {', '.join(sorted(allowed))}")
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._-") or "upload"
    return f"{stem[:80]}{ext}"


def validate_cli_value(value: str, label: str = "input") -> str:
    """Prevent option-injection (leading '-') or control chars in subprocess arguments."""
    text = str(value or "").strip()
    if not text or any(ord(c) < 32 for c in text):
        raise Problem(f"invalid {label}")
    if text.startswith("-"):
        raise Problem(f"invalid {label}: leading '-' is not permitted")
    return text


def safe_child(base: Path, *parts: str) -> Path:
    """Resolve child path under `base` and reject path traversal."""
    root = base.resolve()
    cand = root.joinpath(*parts).resolve()
    if not (cand == root or cand.is_relative_to(root)):
        raise Problem("access denied: path escapes workspace directory")
    return cand


def is_allowed_origin(origin: str | None, host_header: str | None) -> bool:
    """Verify same-origin / loopback Origin header on state-changing local Studio endpoints."""
    if not origin:
        # Non-browser API clients (curl, CLI, pytest) omit Origin
        return True
    parsed = urllib.parse.urlparse(origin)
    orig_host = (parsed.hostname or "").lower()
    if orig_host not in ("127.0.0.1", "localhost", "::1"):
        return False
    if host_header:
        req_host = host_header.split(":", 1)[0].strip("[]").lower()
        if req_host and orig_host != req_host and not (
            orig_host in ("127.0.0.1", "localhost") and req_host in ("127.0.0.1", "localhost")
        ):
            return False
    return True
