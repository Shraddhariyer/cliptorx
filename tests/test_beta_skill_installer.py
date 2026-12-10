"""Tests for Section 2: Portable cross-agent skill bundle, detection, version checks, install & remove."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from cliptorx import cli, skills
from cliptorx.common import Problem


def test_canonical_skill_bundle_and_safe_executable():
    src = skills.canonical_skill_source()
    assert (src / "SKILL.md").is_file()
    assert (src / "references" / "AGENT_WORKFLOWS.md").is_file()
    assert (src / "references" / "MCP_SETUP.md").is_file()
    assert (src / "manifest.json").is_file()

    exe = skills.resolve_safe_executable()
    assert Path(exe["python"]).is_file()
    assert exe["mcp_args"] == ["-m", "cliptorx", "mcp"]


def test_version_compatibility_and_upgrade_detection():
    up_to_date = skills.check_version_compatibility("0.3.0", "0.3.0")
    assert up_to_date["compatible"] is True and up_to_date["upgrade_needed"] is False

    older_beta = skills.check_version_compatibility("0.3.0b1", "0.3.0")
    assert older_beta["compatible"] is True and older_beta["upgrade_needed"] is True

    incompatible = skills.check_version_compatibility("0.2.0", "0.3.0")
    assert incompatible["compatible"] is False and incompatible["upgrade_needed"] is True


def test_skill_install_status_upgrade_and_remove_across_all_agents(tmp_path, capsys):
    fake_home = tmp_path / "home"
    fake_proj = tmp_path / "other_workspace"
    fake_home.mkdir()
    fake_proj.mkdir()

    # Seed existing user MCP server configs to prove non-destructive merging!
    claude_mcp = fake_proj / ".mcp.json"
    claude_mcp.write_text(json.dumps({"mcpServers": {"other_tool": {"command": "echo"}}}), encoding="utf-8")
    codex_dir = fake_home / ".codex"
    codex_dir.mkdir(parents=True)
    (codex_dir / "config.toml").write_text('[mcp_servers.git]\ncommand = "uvx"\nargs = ["mcp-server-git"]\n', encoding="utf-8")

    # Install across all 7 documented agents in user scope + project scope with MCP registration
    rc = cli.main([
        "skill", "install", "--agent", "all", "--scope", "user",
        "--home", str(fake_home), "--target", str(fake_proj), "--with-mcp", "--json",
    ])
    assert rc == 0
    out_user = json.loads(capsys.readouterr().out)
    assert out_user["ok"] is True and len(out_user["installed"]) == len(skills.SUPPORTED_AGENTS)

    # Also test project scope for claude, copilot, opencode, antigravity
    rc_proj = cli.main([
        "skill", "install", "--agent", "claude,copilot,opencode", "--scope", "project",
        "--home", str(fake_home), "--target", str(fake_proj), "--with-mcp", "--json",
    ])
    assert rc_proj == 0
    capsys.readouterr()

    # Preserve existing non-cliptorx MCP server entries cleanly!
    claude_data = json.loads(claude_mcp.read_text(encoding="utf-8"))
    assert "other_tool" in claude_data["mcpServers"]
    assert "cliptorx-mcp" in claude_data["mcpServers"]
    codex_toml = (codex_dir / "config.toml").read_text(encoding="utf-8")
    assert "[mcp_servers.git]" in codex_toml and "[mcp_servers.cliptorx-mcp]" in codex_toml

    # Detect installations & verify compatibility + executable metadata
    rc_st = cli.main([
        "skill", "status", "--scope", "all",
        "--home", str(fake_home), "--target", str(fake_proj), "--json",
    ])
    assert rc_st == 0
    st = json.loads(capsys.readouterr().out)
    user_rows = [r for r in st["installations"] if r["scope"] == "user"]
    assert all(r["installed"] and r["managed_by_cliptorx"] and r["compatibility"]["compatible"] for r in user_rows)

    # Refuse overwriting unmanaged skill folder unless --force is passed
    unmanaged = fake_proj / ".cursor" / "skills" / "cliptorx"
    unmanaged.mkdir(parents=True)
    (unmanaged / "SKILL.md").write_text("custom", encoding="utf-8")
    with pytest.raises(Problem):
        skills.install_skill(["cursor"], scope="project", home=fake_home, project_dir=fake_proj, force=False)
    skills.install_skill(["cursor"], scope="project", home=fake_home, project_dir=fake_proj, force=True)

    # Remove cleanly including MCP entry while keeping unrelated MCP entries intact!
    rc_rm = cli.main([
        "skill", "remove", "--agent", "claude", "--scope", "project",
        "--home", str(fake_home), "--target", str(fake_proj), "--with-mcp", "--json",
    ])
    assert rc_rm == 0
    capsys.readouterr()
    assert not (fake_proj / ".claude" / "skills" / "cliptorx").exists()
    assert "other_tool" in json.loads(claude_mcp.read_text(encoding="utf-8"))["mcpServers"]
    assert "cliptorx-mcp" not in json.loads(claude_mcp.read_text(encoding="utf-8"))["mcpServers"]


def test_export_standalone_portable_skill_zip(tmp_path, capsys):
    rc = cli.main(["skill", "export-bundle", "--out", str(tmp_path), "--json"])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)
    zp = Path(res["zip"])
    assert zp.is_file() and Path(res["sha256_file"]).is_file()
    with zipfile.ZipFile(zp, "r") as zf:
        names = zf.namelist()
    assert "cliptorx/SKILL.md" in names
    assert "cliptorx/references/AGENT_WORKFLOWS.md" in names
    assert "cliptorx/references/MCP_SETUP.md" in names
    assert not any(skills.INSTALL_MARKER in n for n in names)
