"""Safe, non-destructive migration of legacy myclip settings, profiles, brand kits, and SQLite state."""

from __future__ import annotations

import datetime
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from . import common
from .common import write_json

MIGRATION_MARKER = ".migrated-from-myclip.json"


def migrate_sqlite_db(src_db: Path, dst_db: Path, *, dry_run: bool = False) -> bool:
    """Copy a legacy `myclip.db` SQLite database (including WAL state) to `cliptorx.db` without altering `src_db`."""
    if not src_db.is_file() or dst_db.is_file():
        return False
    if dry_run:
        return True
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(str(src_db))
    dst_conn = sqlite3.connect(str(dst_db))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dst_db.is_file()


def migrate_legacy_data(
    target_dir: Path | None = None,
    legacy_dir: Path | None = None,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Non-destructively migrate settings, profiles, brand kits, watchlist, and job DB from myclip to Cliptorx.

    Never deletes or overwrites existing files in either `legacy_dir` or `target_dir`.
    """
    dst = Path(target_dir or common.DATA_DIR).expanduser().resolve()
    src = Path(legacy_dir or common.LEGACY_MYCLIP_DATA_DIR).expanduser().resolve()

    copied_files: list[str] = []
    skipped_existing: list[str] = []
    db_migrated = False

    if not src.is_dir():
        return {
            "ok": True,
            "legacy_found": False,
            "source_dir": str(src),
            "target_dir": str(dst),
            "copied": copied_files,
            "skipped_existing": skipped_existing,
            "db_migrated": False,
            "dry_run": dry_run,
        }

    if not dry_run:
        dst.mkdir(parents=True, exist_ok=True)

    # 1. Top-level settings & watchlist
    for top_name in ("settings.json", "watchlist.txt", "active_profile.txt"):
        s_file = src / top_name
        d_file = dst / top_name
        if s_file.is_file():
            if d_file.exists():
                skipped_existing.append(top_name)
            else:
                if not dry_run:
                    shutil.copy2(s_file, d_file)
                copied_files.append(top_name)

    # 2. Creator profiles &brand kits subdirectories
    for subdir in ("profiles", "brand-kits"):
        s_sub = src / subdir
        if not s_sub.is_dir():
            continue
        d_sub = dst / subdir
        if not dry_run:
            d_sub.mkdir(parents=True, exist_ok=True)
        for item in sorted(s_sub.iterdir()):
            if not item.is_file():
                continue
            if item.suffix.lower() not in (".json", ".txt"):
                continue
            rel_key = f"{subdir}/{item.name}"
            dest_item = d_sub / item.name
            if dest_item.exists():
                skipped_existing.append(rel_key)
            else:
                if not dry_run:
                    shutil.copy2(item, dest_item)
                copied_files.append(rel_key)

    # 3. SQLite job database (myclip.db -> cliptorx.db)
    s_db = src / "myclip.db"
    d_db = dst / "cliptorx.db"
    if s_db.is_file():
        if d_db.is_file():
            skipped_existing.append("cliptorx.db")
        else:
            db_migrated = migrate_sqlite_db(s_db, d_db, dry_run=dry_run)
            if db_migrated:
                copied_files.append("cliptorx.db")

    if not dry_run and (copied_files or not (dst / MIGRATION_MARKER).exists()):
        write_json(
            dst / MIGRATION_MARKER,
            {
                "migrated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "source_dir": str(src),
                "copied": copied_files,
                "db_migrated": db_migrated,
            },
        )

    return {
        "ok": True,
        "legacy_found": True,
        "source_dir": str(src),
        "target_dir": str(dst),
        "copied": copied_files,
        "skipped_existing": skipped_existing,
        "db_migrated": db_migrated,
        "dry_run": dry_run,
    }


def auto_migrate_if_needed(data_dir: Path | None = None) -> None:
    """Perform automatic one-time migration for in-place `myclip.db` or default `~/MyClip` -> `~/Cliptorx`."""
    d = Path(data_dir) if data_dir is not None else common.DATA_DIR
    try:
        # Case A: In-place workspace already containing `myclip.db` without `cliptorx.db`
        legacy_db = d / "myclip.db"
        new_db = d / "cliptorx.db"
        if legacy_db.is_file() and not new_db.exists():
            migrate_sqlite_db(legacy_db, new_db)

        # Case B: Default un-overridden home workspace `~/Cliptorx` when `~/MyClip` exists
        if os.environ.get("CLIPTORX_HOME") or os.environ.get("MYCLIP_HOME"):
            return
        default_target = (Path.home() / "Cliptorx").resolve()
        if d.expanduser().resolve() != default_target:
            return
        if (d / MIGRATION_MARKER).exists():
            return
        legacy_home = Path.home() / "MyClip"
        if legacy_home.is_dir():
            migrate_legacy_data(target_dir=d, legacy_dir=legacy_home)
    except OSError:
        # Never block operation in read-only or sandboxed environments
        pass
