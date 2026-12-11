"""Verify that website and README release links match website/release-manifest.json."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "website" / "release-manifest.json"
INDEX_PATH = ROOT / "website" / "index.html"
README_PATH = ROOT / "README.md"


def verify_local(manifest: dict[str, object]) -> list[str]:
    """Verify local website/index.html and README.md match the release manifest."""
    errors: list[str] = []
    app_url = str(manifest["app_zip_url"])
    skill_url = str(manifest["skill_zip_url"])
    sums_url = str(manifest["sha256sums_url"])
    tag = str(manifest["release_tag"])

    index_text = INDEX_PATH.read_text(encoding="utf-8")
    readme_text = README_PATH.read_text(encoding="utf-8")

    for label, url in [
        ("app_zip_url", app_url),
        ("skill_zip_url", skill_url),
        ("sha256sums_url", sums_url),
    ]:
        if url not in index_text:
            errors.append(f"website/index.html missing {label}: {url}")

    if tag not in index_text:
        errors.append(f"website/index.html missing release_tag: {tag}")
    if app_url not in readme_text:
        errors.append(f"README.md missing app_zip_url: {app_url}")
    if tag not in readme_text:
        errors.append(f"README.md missing release_tag: {tag}")

    for path_label, text in [("website/index.html", index_text), ("README.md", readme_text)]:
        if "/releases/latest" in text:
            errors.append(f"{path_label} must not use /releases/latest (prereleases return 404)")

    return errors


def verify_remote(manifest: dict[str, object]) -> list[str]:
    """Verify public HTTP 200 availability of all release assets in the manifest."""
    errors: list[str] = []
    urls = [
        ("app_zip_url", str(manifest["app_zip_url"]), True),
        ("skill_zip_url", str(manifest["skill_zip_url"]), True),
        ("sha256sums_url", str(manifest["sha256sums_url"]), False),
    ]
    for label, url, expect_zip in urls:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "cliptorx-release-check"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                status = getattr(resp, "status", 200)
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if status != 200:
                    errors.append(f"{label} returned HTTP {status}: {url}")
                elif expect_zip and "text/html" in ctype:
                    errors.append(f"{label} returned text/html instead of ZIP: {url}")
        except Exception as exc:
            errors.append(f"{label} failed ({exc}): {url}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Cliptorx release manifest and links.")
    parser.add_argument("--check-remote", action="store_true", help="Also verify public HTTP 200 asset URLs.")
    args = parser.parse_args()

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    errors = verify_local(manifest)
    if args.check_remote:
        errors.extend(verify_remote(manifest))

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print(f"OK: release-manifest.json ({manifest['release_tag']}) verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
