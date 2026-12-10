"""Tests for non-destructive backward-compatible migration from legacy myclip to Cliptorx."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from cliptorx import branding, cli, config, creator, store
from cliptorx.web.app import create_app


def test_nondestructive_migration_of_settings_profiles_brand_kits_and_sqlite(tmp_path, capsys):
    legacy = tmp_path / "MyClip"
    target = tmp_path / "Cliptorx"
    (legacy / "profiles").mkdir(parents=True)
    (legacy / "brand-kits").mkdir(parents=True)

    # Seed legacy settings.json, creator profile, brand kit, and myclip.db
    (legacy / "settings.json").write_text(json.dumps({"cap_preset": "minimal", "loudness": -16}), encoding="utf-8")
    (legacy / "profiles" / "podcaster.json").write_text(
        json.dumps({"slug": "podcaster", "creator_name": "Dana", "preferred_mode": "podcast", "cap_preset": "pill"}),
        encoding="utf-8",
    )
    (legacy / "profiles" / "_active.txt").write_text("podcaster", encoding="utf-8")
    (legacy / "brand-kits" / "main.json").write_text(
        json.dumps({"enabled": True, "creator_name": "Dana Show", "social_handles": {"youtube": "@DanaShow"}}),
        encoding="utf-8",
    )

    legacy_db = store.JobStore(db_path=legacy / "myclip.db")
    try:
        jid = legacy_db.create_job(source="episode1.mp4", mode="podcast", title="Episode 1", job_id="legacyjob001")
        legacy_db.save_checkpoint(jid, "scan", {"language": "en", "word_count": 42})
    finally:
        legacy_db.close()

    # Run CLI migration
    rc = cli.main(["migrate", "--from", str(legacy), "--to", str(target), "--json"])
    assert rc == 0
    res = json.loads(capsys.readouterr().out)
    assert res["ok"] is True
    assert res["legacy_found"] is True
    assert res["db_migrated"] is True
    assert "settings.json" in res["copied"]
    assert "profiles/podcaster.json" in res["copied"]
    assert "brand-kits/main.json" in res["copied"]
    assert "cliptorx.db" in res["copied"]

    # Verify target loads migrated config, profile, brand kit, and SQLite job state cleanly
    loaded_cfg = config.load(data_dir=target)
    assert loaded_cfg["cap_preset"] == "minimal"
    assert loaded_cfg["loudness"] == -16

    prof = creator.load_profile("podcaster", data_dir=target)
    assert prof is not None and prof.creator_name == "Dana"
    assert creator.get_active_profile_name(data_dir=target) == "podcaster"

    kit = branding.load_brand_kit("main", data_dir=target)
    assert kit is not None and kit["creator_name"] == "Dana Show"

    new_db = store.JobStore(data_dir=target)
    try:
        job = new_db.get_job("legacyjob001")
        assert job is not None and job["title"] == "Episode 1"
        cp = new_db.load_checkpoint("legacyjob001", "scan")
        assert cp == {"language": "en", "word_count": 42}
    finally:
        new_db.close()

    # Verify original legacy myclip files were NOT deleted or mutated
    assert (legacy / "settings.json").is_file()
    assert (legacy / "profiles" / "podcaster.json").is_file()
    assert (legacy / "brand-kits" / "main.json").is_file()
    assert (legacy / "myclip.db").is_file()

    # Re-running migration skips existing files rather than overwriting newer Cliptorx changes
    config.save_user_settings({"cap_preset": "hormozi"}, data_dir=target)
    rc2 = cli.main(["migrate", "--from", str(legacy), "--to", str(target), "--json"])
    assert rc2 == 0
    res2 = json.loads(capsys.readouterr().out)
    assert "settings.json" in res2["skipped_existing"]
    assert config.load(data_dir=target)["cap_preset"] == "hormozi"


def test_inplace_myclip_db_auto_migration_and_legacy_project_studio_discovery(tmp_path, monkeypatch):
    ws = tmp_path / "existing_ws"
    ws.mkdir()
    conn = sqlite3.connect(str(ws / "myclip.db"))
    conn.close()
    legacy_store = store.JobStore(db_path=ws / "myclip.db")
    try:
        legacy_store.create_job(source="lecture.mp4", mode="educational", title="Lecture", job_id="inplace12345")
    finally:
        legacy_store.close()

    # Opening JobStore on `ws` auto-migrates `myclip.db` -> `cliptorx.db` non-destructively
    migrated_store = store.JobStore(data_dir=ws)
    try:
        assert (ws / "cliptorx.db").is_file()
        assert (ws / "myclip.db").is_file()
        assert migrated_store.get_job("inplace12345")["title"] == "Lecture"
    finally:
        migrated_store.close()

    # Verify Studio discovers existing legacy MyClip projects when CLIPTORX_INCLUDE_LEGACY=1
    fake_home = tmp_path / "home"
    legacy_proj = fake_home / "MyClip" / "2026-12-10" / "podcast" / "ep1"
    legacy_proj.mkdir(parents=True)
    (legacy_proj / "clips.json").write_text(
        json.dumps({"source": {"title": "Legacy Podcast"}, "clips": [{"id": "01_intro", "file": "01_intro.mp4"}]}),
        encoding="utf-8",
    )
    new_home = fake_home / "Cliptorx"
    new_home.mkdir(parents=True)

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.setenv("CLIPTORX_INCLUDE_LEGACY", "1")
    app = create_app(data_dir=new_home)
    route = next(r for r in app.routes if getattr(r, "path", None) == "/api/projects")
    projects = route.endpoint()["projects"]
    assert any(p["source"].get("title") == "Legacy Podcast" and p["legacy"] is True for p in projects)
