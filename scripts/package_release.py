"""Build a clean, reproducible source release ZIP archive + SHA256 checksums."""

from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    tomllib = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent

EXCLUDE_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "StreamClips",
    "local_test_media",
    "local_acceptance_evidence",
    "test_media",
    "Cliptorx",
    "MyClip",
    "workspace",
    "output",
    "dist",
    "build",
    "profiles",
    "brand-kits",
    "creator-profiles",
    "samples",
}

EXCLUDE_FILENAMES = {
    "settings.json",
    "active_profile.txt",
    "_active.txt",
    "_last_style.json",
    ".migrated-from-myclip.json",
    ".cliptorx-install.json",
    ".myclip-install.json",
}

EXCLUDE_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".mp4",
    ".mkv",
    ".mov",
    ".flv",
    ".ts",
    ".mp3",
    ".m4a",
    ".db",
    ".db-wal",
    ".db-shm",
    ".egg-info",
}


def read_version(root: Path = ROOT) -> str:
    txt = (root / "pyproject.toml").read_text(encoding="utf-8")
    if tomllib is not None:
        return str(tomllib.loads(txt)["project"]["version"])
    import re
    m = re.search(r'^version\s*=\s*"([^"]+)"', txt, re.M)
    if not m:
        raise RuntimeError("Could not parse version from pyproject.toml")
    return m.group(1)


def validate_version_consistency(root: Path = ROOT) -> str:
    """Verify pyproject.toml, src/cliptorx/__init__.py, and skill manifest.json share one version."""
    import json
    import re

    ver = read_version(root)
    init_txt = (root / "src" / "cliptorx" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', init_txt, re.M)
    init_ver = m.group(1) if m else ""
    manifest_p = root / ".agents" / "skills" / "cliptorx" / "manifest.json"
    manifest = json.loads(manifest_p.read_text(encoding="utf-8")) if manifest_p.is_file() else {}
    man_ver = str(manifest.get("version") or "")
    min_ver = str(manifest.get("min_cliptorx_version") or "")
    if len({ver, init_ver, man_ver, min_ver}) != 1:
        raise RuntimeError(
            f"Version mismatch: pyproject={ver!r}, __init__={init_ver!r}, "
            f"manifest.version={man_ver!r}, manifest.min_cliptorx_version={min_ver!r}"
        )
    return ver


def should_include(rel_path: Path) -> bool:
    for part in rel_path.parts:
        if part in EXCLUDE_DIRS or part.endswith(".egg-info"):
            return False
    if rel_path.name in EXCLUDE_FILENAMES:
        return False
    if rel_path.suffix.lower() in EXCLUDE_SUFFIXES:
        return False
    return True


def build_release_zip(out_dir: Path | None = None, root: Path = ROOT) -> tuple[Path, Path]:
    version = validate_version_consistency(root)
    dest_dir = out_dir or (root / "dist")
    dest_dir.mkdir(parents=True, exist_ok=True)
    archive_stem = f"cliptorx-v{version}"
    zip_path = dest_dir / f"{archive_stem}.zip"

    files = sorted(
        (p for p in root.rglob("*") if p.is_file() and should_include(p.relative_to(root))),
        key=lambda p: p.relative_to(root).as_posix(),
    )

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in files:
            rel = file_path.relative_to(root).as_posix()
            # Normalize ZIP timestamps for deterministic SHA256 digests
            zi = zipfile.ZipInfo(f"{archive_stem}/{rel}", date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            if rel.endswith(".sh"):
                zi.external_attr = 0o755 << 16
            zf.writestr(zi, file_path.read_bytes())

        # Expose authoritative SKILL.md directly at the archive root for agent discovery
        auth_skill = root / ".agents" / "skills" / "cliptorx" / "SKILL.md"
        if auth_skill.exists():
            zi_skill = zipfile.ZipInfo(f"{archive_stem}/SKILL.md", date_time=(2026, 1, 1, 0, 0, 0))
            zi_skill.compress_type = zipfile.ZIP_DEFLATED
            zi_skill.external_attr = 0o644 << 16
            zf.writestr(zi_skill, auth_skill.read_bytes())

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    sha_file = dest_dir / f"{zip_path.name}.sha256"
    sha_line = f"{digest}  {zip_path.name}\n"
    sha_file.write_text(sha_line, encoding="utf-8")
    (dest_dir / "SHA256SUMS.txt").write_text(sha_line, encoding="utf-8")
    return zip_path, sha_file


def build_skill_zip(out_dir: Path | None = None, root: Path = ROOT) -> tuple[Path, Path]:
    version = validate_version_consistency(root)
    dest_dir = out_dir or (root / "dist")
    dest_dir.mkdir(parents=True, exist_ok=True)
    skill_root = root / ".agents" / "skills" / "cliptorx"
    zip_path = dest_dir / f"cliptorx-skill-v{version}.zip"
    files = sorted(
        (p for p in skill_root.rglob("*") if p.is_file() and p.name not in (".cliptorx-install.json", ".cliptorx-installed.json", ".myclip-installed.json")),
        key=lambda p: p.relative_to(skill_root).as_posix(),
    )
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        seen_rels: set[str] = set()
        for file_path in files:
            rel = file_path.relative_to(skill_root).as_posix()
            seen_rels.add(rel)
            zi = zipfile.ZipInfo(f"cliptorx/{rel}", date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, file_path.read_bytes())

        # Bundle the full Cliptorx processing engine so the skill ZIP is self-contained
        engine_files = [
            "pyproject.toml",
            "LICENSE",
            "README.md",
            "AGENTS.md",
            "CLAUDE.md",
            "GEMINI.md",
            "install.ps1",
            "install.sh",
            "docs/THIRD_PARTY_NOTICES.md",
        ]
        for rel in engine_files:
            p = root / rel
            if p.is_file() and rel not in seen_rels:
                seen_rels.add(rel)
                zi = zipfile.ZipInfo(f"cliptorx/{rel}", date_time=(2026, 1, 1, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = (0o755 if rel.endswith(".sh") else 0o644) << 16
                zf.writestr(zi, p.read_bytes())
        src_dir = root / "src" / "cliptorx"
        for p in sorted(src_dir.rglob("*"), key=lambda x: x.as_posix()):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                rel = p.relative_to(root).as_posix()
                if rel not in seen_rels:
                    seen_rels.add(rel)
                    zi = zipfile.ZipInfo(f"cliptorx/{rel}", date_time=(2026, 1, 1, 0, 0, 0))
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    zi.external_attr = 0o644 << 16
                    zf.writestr(zi, p.read_bytes())
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    sha_file = dest_dir / f"{zip_path.name}.sha256"
    sha_file.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    return zip_path, sha_file


def main() -> int:
    parser = argparse.ArgumentParser(description="Package clean Cliptorx release ZIP, portable skill bundle, & SHA256 checksums.")
    parser.add_argument("--out", help="output directory (default: ./dist)")
    args = parser.parse_args()
    out_p = Path(args.out).resolve() if args.out else None
    zpath, spath = build_release_zip(out_p)
    szpath, sspath = build_skill_zip(out_p)
    dest = zpath.parent
    combined = spath.read_text(encoding="utf-8") + sspath.read_text(encoding="utf-8")
    (dest / "SHA256SUMS.txt").write_text(combined, encoding="utf-8")
    print(f"Built {zpath} ({zpath.stat().st_size:,} bytes)")
    print(f"Built {szpath} ({szpath.stat().st_size:,} bytes)")
    print("SHA256SUMS:")
    print(combined.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
