"""Alembic migration helpers for Issued.

This is the only module in the project that imports alembic directly.
Everything else (CLI, serve) goes through the functions below.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory

from .config import DATA_DIR, RESOURCE_ROOT
from .logging_config import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Alembic config object — reused by every public function
# ---------------------------------------------------------------------------

def _alembic_cfg() -> AlembicConfig:
    """Build an AlembicConfig that points at our alembic.ini."""
    ini_path = RESOURCE_ROOT / "alembic.ini"
    cfg = AlembicConfig(str(ini_path))
    # Override script_location to an absolute path so it works regardless
    # of the current working directory.
    cfg.set_main_option("script_location", str(RESOURCE_ROOT / "migrations"))
    return cfg


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

DB_PATH = DATA_DIR / "library.db"


def ensure_ongoing_series_table() -> bool:
    """Create ``ongoing_series`` if it is missing.

    Returns True when the table was created.  Used when ``alembic_version``
    is already at head (e.g. 0002) but the table was never applied or was
    removed — ``upgrade`` would otherwise no-op.
    """
    if not DB_PATH.exists():
        return False
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ongoing_series'"
        )
        if cur.fetchone() is not None:
            return False
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute(
            """
            CREATE TABLE ongoing_series (
                folder_id INTEGER NOT NULL PRIMARY KEY
                    REFERENCES folders(id) ON DELETE CASCADE,
                marked_at DATETIME NOT NULL
            )
            """
        )
        conn.commit()
        logger.warning(
            "Created missing ongoing_series table (schema repair; DB was already at head)."
        )
        return True
    finally:
        conn.close()


def ensure_tags_tables() -> bool:
    """Create ``tags`` and ``comic_tags`` if they are missing.

    Returns True when at least one table was created.  Used when
    ``alembic_version`` is already at head but the tables were never applied.
    """
    if not DB_PATH.exists():
        return False
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        created = False

        cur = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tags'"
        )
        if cur.fetchone() is None:
            conn.execute(
                """
                CREATE TABLE tags (
                    id   INTEGER NOT NULL PRIMARY KEY,
                    name TEXT    NOT NULL UNIQUE
                )
                """
            )
            conn.execute("CREATE UNIQUE INDEX ix_tags_name ON tags (name)")
            created = True

        cur = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='comic_tags'"
        )
        if cur.fetchone() is None:
            conn.execute(
                """
                CREATE TABLE comic_tags (
                    comic_id INTEGER NOT NULL REFERENCES comics(id) ON DELETE CASCADE,
                    tag_id   INTEGER NOT NULL REFERENCES tags(id)   ON DELETE CASCADE,
                    PRIMARY KEY (comic_id, tag_id)
                )
                """
            )
            created = True

        if created:
            conn.commit()
            logger.warning(
                "Created missing tags/comic_tags tables (schema repair; DB was already at head)."
            )
        return created
    finally:
        conn.close()


def _backup_db() -> None:
    """Create a consistent SQLite backup, including committed WAL changes."""
    if DB_PATH.exists():
        backup_path = DB_PATH.with_suffix(".db.bak")
        temporary_path = backup_path.with_suffix(".bak.tmp")
        with closing(sqlite3.connect(DB_PATH)) as source, closing(sqlite3.connect(temporary_path)) as target:
            source.backup(target)
        temporary_path.replace(backup_path)


def _alembic_version_exists() -> bool:
    """Return True when the alembic_version table is present in the DB."""
    if not DB_PATH.exists():
        return False
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='alembic_version'"
        )
        return cur.fetchone() is not None
    finally:
        conn.close()


def run_migrations(backup: bool = True) -> None:
    """Run ``alembic upgrade head``.

    If *backup* is True and library.db already exists, a copy is made first.
    """
    if backup:
        _backup_db()
    alembic_command.upgrade(_alembic_cfg(), "head")


# Last revision that only creates tables. ``create_all`` already gives a
# legacy DB everything up to here; later revisions rewrite data and must run.
LEGACY_BASELINE = "0003"


def stamp_if_needed() -> None:
    """Stamp an existing (legacy) database to ``LEGACY_BASELINE``.

    Called before ``serve`` and ``scan`` touch the DB.  If the DB already has an
    alembic_version row this is a no-op.  If the DB exists but has no
    alembic_version table (i.e. it was created by the old
    ``create_all`` path), we stamp it to the baseline so that the following
    ``upgrade`` runs the data migrations it has never seen.
    """
    if not DB_PATH.exists():
        return                          # nothing to stamp; init_db will create it
    if _alembic_version_exists():
        return                          # already managed
    # Legacy DB — tables exist but no version info.  Stamp without running
    # the table-creating migrations (tables are already there).
    alembic_command.stamp(_alembic_cfg(), LEGACY_BASELINE)


def get_status() -> tuple[str | None, str]:
    """Return (current_revision, head_revision).

    current_revision is None when the DB does not exist or has never
    been stamped/migrated.
    """
    cfg = _alembic_cfg()

    # Head is a static property of the migration scripts — no DB needed.
    script = ScriptDirectory.from_config(cfg)
    head_rev: str = script.get_current_head() or "unknown"

    # Current requires reading the DB.
    if not DB_PATH.exists() or not _alembic_version_exists():
        return None, head_rev

    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute("SELECT version_num FROM alembic_version")
        row = cur.fetchone()
        return (row[0] if row else None), head_rev
    finally:
        conn.close()
