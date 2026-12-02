"""Non-destructive backup and idempotent SQLite -> Neon PostgreSQL migration script.

Creates a consistent point-in-time SQLite backup first, initializes Neon schema,
transfers all users, preferences, practice sessions (including audio blobs),
coaching reports, and lesson progress while preserving original IDs and
updating BIGSERIAL sequences cleanly.

Usage:
    python scripts/migrate_sqlite_to_neon.py
    python scripts/migrate_sqlite_to_neon.py --backup-only
    python scripts/migrate_sqlite_to_neon.py --verify-only
"""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import database  # noqa: E402


def _load_optional_env_file(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def backup_sqlite_database(
    source_db: Path = database.DB_PATH,
    backup_dir: Optional[Path] = None,
) -> Path:
    """Create a safe online snapshot of the SQLite database without altering source_db."""
    source_db = Path(source_db)
    if not source_db.is_file():
        raise FileNotFoundError(f"Source SQLite database not found: {source_db}")

    out_dir = Path(backup_dir) if backup_dir else (source_db.parent / "backups")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = out_dir / f"swarasadhana_backup_{stamp}.db"

    src_uri = f"file:{source_db.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(src_uri, uri=True) as src_conn:
        with sqlite3.connect(str(backup_path)) as dst_conn:
            src_conn.backup(dst_conn)
    return backup_path


def _read_sqlite_counts(sqlite_db: Path) -> Dict[str, int]:
    uri = f"file:{Path(sqlite_db).resolve().as_posix()}?mode=ro"
    tables = ["users", "user_preferences", "practice_sessions", "coaching_reports", "lesson_progress"]
    counts: Dict[str, int] = {}
    with sqlite3.connect(uri, uri=True) as conn:
        for table in tables:
            counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    return counts


def _read_postgres_counts(pg_dsn: str) -> Dict[str, Any]:
    tables = ["users", "user_preferences", "practice_sessions", "coaching_reports", "lesson_progress"]
    counts: Dict[str, Any] = {}
    with database.get_connection(pg_dsn) as conn:
        for table in tables:
            counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()["count"])
        orphan_sessions = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM practice_sessions s LEFT JOIN users u ON u.id = s.user_id WHERE u.id IS NULL"
            ).fetchone()["cnt"]
        )
        orphan_prefs = int(
            conn.execute(
                "SELECT COUNT(*) AS cnt FROM user_preferences p LEFT JOIN users u ON u.id = p.user_id WHERE u.id IS NULL"
            ).fetchone()["cnt"]
        )
    counts["orphan_sessions"] = orphan_sessions
    counts["orphan_preferences"] = orphan_prefs
    return counts


def migrate_sqlite_to_postgres(
    source_db: Path = database.DB_PATH,
    database_url: Optional[str] = None,
    backup_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Back up local SQLite and migrate all records idempotently into Neon PostgreSQL."""
    raw_dsn = (database_url or os.environ.get("DATABASE_URL", "")).strip()
    if not database._is_pg_dsn(raw_dsn):
        raise ValueError("DATABASE_URL must be a valid postgres:// or postgresql:// connection string.")
    pg_dsn = database._normalize_pg_url(raw_dsn)

    backup_path = backup_sqlite_database(source_db=source_db, backup_dir=backup_dir)
    sqlite_counts = _read_sqlite_counts(source_db)

    database.init_db(pg_dsn)

    src_uri = f"file:{Path(source_db).resolve().as_posix()}?mode=ro"
    with sqlite3.connect(src_uri, uri=True) as src_conn:
        src_conn.row_factory = sqlite3.Row
        users = src_conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
        prefs = src_conn.execute("SELECT * FROM user_preferences ORDER BY user_id ASC").fetchall()
        sessions = src_conn.execute("SELECT * FROM practice_sessions ORDER BY id ASC").fetchall()
        reports = src_conn.execute("SELECT * FROM coaching_reports ORDER BY id ASC").fetchall()
        lessons = src_conn.execute("SELECT * FROM lesson_progress").fetchall()

    with database.get_connection(pg_dsn) as pg_conn:
        cur = pg_conn.cursor()

        for u in users:
            cur.execute(
                """
                INSERT INTO users (id, email, password_hash, full_name, preferred_shruti, avatar_icon, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    int(u["id"]),
                    u["email"],
                    u["password_hash"],
                    u["full_name"],
                    u["preferred_shruti"] or "1 Kattai (C)",
                    u["avatar_icon"] or "🎵",
                    u["created_at"],
                ),
            )

        for p in prefs:
            cur.execute(
                """
                INSERT INTO user_preferences (user_id, count_in_enabled, count_in_sound_enabled, default_octave)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (user_id) DO NOTHING
                """,
                (
                    int(p["user_id"]),
                    int(p["count_in_enabled"]),
                    int(p["count_in_sound_enabled"]),
                    p["default_octave"] or "Madhya Sthayi (Middle Octave)",
                ),
            )

        for s in sessions:
            sync_id = s["client_sync_id"] or f"legacy_{int(s['id'])}"
            audio_val = bytes(s["audio_blob"]) if s["audio_blob"] is not None else None
            cur.execute(
                """
                INSERT INTO practice_sessions (
                    id, user_id, timestamp, target_swara, swara_variant, shruti,
                    target_hz, detected_hz, accuracy_percent, pitch_diff_cents,
                    stability_std, duration_sec, result_label, feedback_message,
                    audio_blob, client_sync_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    int(s["id"]),
                    int(s["user_id"]),
                    s["timestamp"],
                    s["target_swara"],
                    s["swara_variant"] or "",
                    s["shruti"],
                    s["target_hz"],
                    float(s["detected_hz"]),
                    float(s["accuracy_percent"]),
                    float(s["pitch_diff_cents"]),
                    float(s["stability_std"]),
                    float(s["duration_sec"]),
                    s["result_label"],
                    s["feedback_message"] or "",
                    audio_val,
                    sync_id,
                ),
            )

        for r in reports:
            cur.execute(
                """
                INSERT INTO coaching_reports (
                    id, session_id, user_id, strengths, improvements, feedback,
                    recommended_exercise, recommended_swara, recommended_duration,
                    comparison_text, coaching_source, report_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    int(r["id"]),
                    int(r["session_id"]),
                    int(r["user_id"]),
                    r["strengths"],
                    r["improvements"],
                    r["feedback"],
                    r["recommended_exercise"],
                    r["recommended_swara"],
                    r["recommended_duration"],
                    r["comparison_text"],
                    r["coaching_source"] or "Carnatic Expert Rule Coach",
                    r["report_json"],
                    r["created_at"],
                ),
            )

        for lp in lessons:
            cur.execute(
                """
                INSERT INTO lesson_progress (user_id, lesson_id, status, best_accuracy, completed_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (user_id, lesson_id) DO NOTHING
                """,
                (
                    int(lp["user_id"]),
                    lp["lesson_id"],
                    lp["status"],
                    float(lp["best_accuracy"] or 0.0),
                    lp["completed_at"],
                ),
            )

        # Advance BIGSERIAL sequences safely past existing migrated IDs
        for tbl in ("users", "practice_sessions", "coaching_reports"):
            cur.execute(
                f"SELECT setval(pg_get_serial_sequence('{tbl}', 'id'), COALESCE((SELECT MAX(id) FROM {tbl}), 1), true)"
            )

        pg_conn.commit()

    pg_counts = _read_postgres_counts(pg_dsn)
    return {
        "backup_path": str(backup_path),
        "sqlite_counts": sqlite_counts,
        "postgres_counts": pg_counts,
    }


def main() -> int:
    _load_optional_env_file(PROJECT_ROOT / "flask_backend" / ".env")
    _load_optional_env_file(PROJECT_ROOT / ".env")

    parser = argparse.ArgumentParser(description="Back up SQLite and migrate records to Neon PostgreSQL.")
    parser.add_argument("--sqlite", type=Path, default=database.DB_PATH, help="Path to source SQLite DB.")
    parser.add_argument("--backup-only", action="store_true", help="Only create SQLite backup without migrating.")
    parser.add_argument("--verify-only", action="store_true", help="Compare SQLite and Neon row counts.")
    args = parser.parse_args()

    if args.backup_only:
        b = backup_sqlite_database(args.sqlite)
        counts = _read_sqlite_counts(args.sqlite)
        print(f"Backup created: {b}")
        print(f"SQLite counts: {counts}")
        return 0

    raw_dsn = os.environ.get("DATABASE_URL", "").strip()
    if not database._is_pg_dsn(raw_dsn):
        print("ERROR: DATABASE_URL environment variable is not set to a Neon PostgreSQL URL.", file=sys.stderr)
        return 1

    try:
        if args.verify_only:
            print("SQLite counts:", _read_sqlite_counts(args.sqlite))
            print("Neon counts:", _read_postgres_counts(database._normalize_pg_url(raw_dsn)))
            return 0

        result = migrate_sqlite_to_postgres(source_db=args.sqlite, database_url=raw_dsn)
        print("Migration complete.")
        print("Backup:", result["backup_path"])
        print("SQLite:", result["sqlite_counts"])
        print("Neon:", result["postgres_counts"])
        return 0
    finally:
        database.close_pg_pools()


if __name__ == "__main__":
    raise SystemExit(main())
