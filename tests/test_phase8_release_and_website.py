"""Phase 8 tests: static website, OSS governance docs, third-party notices, and reproducible ZIP packager."""

from __future__ import annotations

import hashlib
import importlib.util
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_packager():
    spec = importlib.util.spec_from_file_location("package_release", ROOT / "scripts" / "package_release.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_website_and_oss_governance_files_present_and_clean():
    for rel in (
        "website/index.html",
        "website/styles.css",
        "website/app.js",
        "LICENSE",
        "SECURITY.md",
        "CODE_OF_CONDUCT.md",
        "CHANGELOG.md",
        "docs/AGENT_GUIDE.md",
        "docs/ARCHITECTURE.md",
        "docs/TROUBLESHOOTING.md",
        "docs/THIRD_PARTY_NOTICES.md",
        ".github/ISSUE_TEMPLATE/bug_report.md",
        ".github/ISSUE_TEMPLATE/feature_request.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/workflows/release.yml",
    ):
        p = ROOT / rel
        assert p.is_file() and p.stat().st_size > 100, f"missing or empty {rel}"

    html = (ROOT / "website/index.html").read_text(encoding="utf-8")
    assert "styles.css" in html and "app.js" in html
    assert "Zero Subscriptions" in html
    assert "no video uploads happen here" in html.lower()
    assert "stripe.com" not in html.lower()


def test_reproducible_release_zip_and_sha256(tmp_path: Path):
    pkg = _load_packager()
    z1, s1 = pkg.build_release_zip(out_dir=tmp_path / "r1", root=ROOT)
    z2, _ = pkg.build_release_zip(out_dir=tmp_path / "r2", root=ROOT)

    assert z1.is_file() and s1.is_file()
    h1 = hashlib.sha256(z1.read_bytes()).hexdigest()
    h2 = hashlib.sha256(z2.read_bytes()).hexdigest()
    assert h1 == h2  # deterministic reproducible archive
    assert s1.read_text(encoding="utf-8").startswith(h1)

    with zipfile.ZipFile(z1, "r") as zf:
        names = zf.namelist()
        root_skill = next((n for n in names if n.count("/") == 1 and n.endswith("/SKILL.md")), None)
        auth_skill = next((n for n in names if n.endswith("/.agents/skills/cliptorx/SKILL.md")), None)
        assert root_skill is not None, "Root-level SKILL.md must be exposed in application ZIP"
        assert auth_skill is not None
        assert zf.read(root_skill) == zf.read(auth_skill)
        agents_md = zf.read(next(n for n in names if n.count("/") == 1 and n.endswith("/AGENTS.md"))).decode("utf-8")
        assert "AI-powered creator skill" in agents_md
        assert "cliptorx.exe --help" in agents_md
    assert any(n.endswith("/pyproject.toml") for n in names)
    assert any(n.endswith("/install.ps1") for n in names)
    assert any(n.endswith("/website/index.html") for n in names)
    assert any(n.endswith("/src/cliptorx/cli.py") for n in names)
    assert any(n.endswith("/src/cliptorx/creator.py") for n in names)
    assert any(n.endswith("/src/cliptorx/editing.py") for n in names)
    assert any(n.endswith("/src/cliptorx/review.py") for n in names)
    # Exclude local environments, caches, profiles, brand-kits, settings, and generated video artifacts
    assert not any(
        "/.venv/" in n
        or "/.git/" in n
        or "/StreamClips/" in n
        or "/profiles/" in n
        or "/brand-kits/" in n
        or n.endswith("/settings.json")
        or n.endswith(".mp4")
        for n in names
    )


def test_creator_readiness_summary_includes_verification_and_examples(tmp_path):
    from cliptorx.setup_env import format_creator_readiness_summary

    summary = format_creator_readiness_summary(
        profile="core",
        py_exe="python",
        models_downloaded=True,
        smoke_ok=True,
        output_dir=tmp_path,
    )
    assert "### Cliptorx is ready!" in summary
    assert "### What has been set up" in summary
    assert "### Verification" in summary
    assert "Rendering test results: Passed" in summary
    assert str(tmp_path) in summary
    assert (tmp_path / "CREATOR_READY.md").is_file()
    assert "Find today's biggest GTA 6 streams." in summary
    assert "cliptorx.exe --help" not in summary


def test_skill_zip_is_self_contained(tmp_path):
    from scripts.package_release import build_skill_zip

    sz, _ = build_skill_zip(tmp_path)
    with zipfile.ZipFile(sz, "r") as zf:
        names = set(zf.namelist())
    assert "cliptorx/SKILL.md" in names
    assert "cliptorx/pyproject.toml" in names
    assert "cliptorx/install.ps1" in names
    assert "cliptorx/LICENSE" in names
    assert "cliptorx/src/cliptorx/cli.py" in names
