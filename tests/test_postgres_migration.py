"""Tests for dual SQLite/PostgreSQL database layer, Neon SSL/pooling, and backup/migration."""

import base64
import os
from pathlib import Path
import sqlite3
import uuid
import pytest

import database
from flask_backend.app import _load_optional_env, create_app
from scripts.migrate_sqlite_to_neon import backup_sqlite_database, migrate_sqlite_to_postgres


def test_normalize_pg_url_and_ssl_mode():
    url1 = database._normalize_pg_url("postgres://u:p@ep-cool.neon.tech/swarasadhana")
    assert url1.startswith("postgresql://u:p@ep-cool.neon.tech/swarasadhana")
    assert "sslmode=require" in url1

    url2 = database._normalize_pg_url("postgresql://u:p@ep-cool.neon.tech/db?sslmode=verify-full")
    assert url2.count("sslmode=") == 1
    assert "sslmode=verify-full" in url2


def test_dual_target_keeps_streamlit_and_tmp_paths_on_sqlite(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@ep.neon.tech/neondb")
    monkeypatch.delenv("SWARASADHANA_FORCE_SQLITE", raising=False)

    # Default DB_PATH routes to Neon PostgreSQL when DATABASE_URL is configured
    is_pg, pg_url, _ = database.resolve_database_target(database.DB_PATH)
    assert is_pg is True
    assert "sslmode=require" in pg_url

    # Isolated SQLite test DB path always stays on SQLite
    isolated = tmp_path / "isolated.db"
    is_pg_iso, _, sqlite_iso = database.resolve_database_target(isolated)
    assert is_pg_iso is False
    assert sqlite_iso == isolated

    # Streamlit desktop safety flag forces local SQLite even for DB_PATH
    monkeypatch.setenv("SWARASADHANA_FORCE_SQLITE", "1")
    is_pg_forced, _, sqlite_default = database.resolve_database_target(database.DB_PATH)
    assert is_pg_forced is False
    assert sqlite_default == database.DB_PATH


def test_qmark_translation_preserves_string_literals():
    sql = "SELECT * FROM users WHERE email = ? AND full_name != 'Why?'"
    translated = database._translate_qmarks_to_percent(sql)
    assert translated == "SELECT * FROM users WHERE email = %s AND full_name != 'Why?'"


def test_sqlite_online_backup_preserves_source(tmp_path):
    src = tmp_path / "source.db"
    database.init_db(src)
    ok, _, user = database.create_user("raga@test.com", "Secret123", "Raga Tester", db_path=src)
    assert ok and user is not None
    sid = database.save_practice_session(
        user_id=user["id"],
        target_swara="Sa",
        swara_variant="Shadjam (S)",
        shruti="1 Kattai (C)",
        target_hz=261.63,
        detected_hz=261.5,
        accuracy_percent=97.0,
        pitch_diff_cents=-0.9,
        stability_std=2.0,
        duration_sec=2.1,
        result_label="Excellent",
        audio_bytes=b"RIFF_TEST",
        db_path=src,
    )
    assert sid > 0

    backup_dir = tmp_path / "backups"
    backup_file = backup_sqlite_database(source_db=src, backup_dir=backup_dir)
    assert backup_file.is_file()

    with sqlite3.connect(str(backup_file)) as bconn:
        assert bconn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert bconn.execute("SELECT audio_blob FROM practice_sessions").fetchone()[0] == b"RIFF_TEST"


def test_sqlite_to_postgres_migration_queries_and_sequences(monkeypatch, tmp_path):
    """Verify full SQLite->Postgres migration executes every INSERT, BLOB, sync ID, and setval."""
    src = tmp_path / "migrate_src.db"
    database.init_db(src)
    ok, _, user = database.create_user("legacy@test.com", "Secret123", "Legacy User", db_path=src)
    assert ok and user is not None
    sid = database.save_practice_session(
        user_id=user["id"],
        target_swara="Pa",
        swara_variant="Panchamam (P)",
        shruti="1 Kattai (C)",
        target_hz=392.44,
        detected_hz=392.0,
        accuracy_percent=94.5,
        pitch_diff_cents=-1.9,
        stability_std=3.1,
        duration_sec=2.4,
        result_label="Excellent",
        audio_bytes=b"AUDIO_BYTES",
        db_path=src,
    )
    database.save_coaching_report(
        session_id=sid,
        user_id=user["id"],
        strengths="Steady pitch",
        improvements="None",
        feedback="Good",
        recommended_exercise="Hold Pa",
        db_path=src,
    )
    database.mark_lesson_status(user["id"], "lesson_sa_1", "completed", 95.0, db_path=src)

    executed_queries = []

    class FakeCursor:
        def __init__(self):
            self._last = None

        @property
        def rowcount(self):
            return 1

        def execute(self, sql, params=None):
            pg_sql = database._translate_qmarks_to_percent(sql)
            executed_queries.append((pg_sql.strip(), params))
            if "SELECT COUNT(*) FROM" in sql:
                self._last = {"count": 1}
            elif "orphan" in sql or "LEFT JOIN users" in sql:
                self._last = {"cnt": 0}
            elif "SELECT 1" in sql:
                self._last = {"?column?": 1}
            else:
                self._last = {"id": 1}
            return self

        def fetchone(self):
            return self._last

        def fetchall(self):
            return []

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def cursor(self):
            return FakeCursor()

        def execute(self, sql, params=None):
            return FakeCursor().execute(sql, params)

        def commit(self):
            pass

    monkeypatch.setattr(database, "get_connection", lambda *a, **kw: FakeConn())

    res = migrate_sqlite_to_postgres(
        source_db=src,
        database_url="postgresql://user:pass@ep-test.neon.tech/swarasadhana",
        backup_dir=tmp_path / "backups",
    )
    assert Path(res["backup_path"]).is_file()
    assert res["sqlite_counts"]["users"] == 1
    assert res["sqlite_counts"]["practice_sessions"] == 1
    assert res["postgres_counts"]["orphan_sessions"] == 0

    sql_text = "\n".join(q[0] for q in executed_queries)
    assert "CREATE TABLE IF NOT EXISTS users" in sql_text
    assert "BYTEA" in sql_text
    assert "INSERT INTO users" in sql_text
    assert "INSERT INTO practice_sessions" in sql_text
    assert "setval(pg_get_serial_sequence('users', 'id')" in sql_text
    # Ensure legacy NULL client_sync_id got backfilled deterministically
    session_inserts = [p for q, p in executed_queries if "INSERT INTO practice_sessions" in q]
    assert session_inserts[0][-1] == f"legacy_{sid}"


def _resolve_live_neon_url() -> str:
    if os.environ.get("RUN_LIVE_NEON_TESTS") != "1" and not os.environ.get("NEON_TEST_DATABASE_URL"):
        return ""
    explicit = os.environ.get("NEON_TEST_DATABASE_URL", "").strip()
    if database._is_pg_dsn(explicit):
        return explicit
    _load_optional_env(Path(__file__).resolve().parent.parent / "flask_backend" / ".env")
    env_url = os.environ.get("DATABASE_URL", "").strip()
    return env_url if database._is_pg_dsn(env_url) else ""


@pytest.mark.skipif(
    not _resolve_live_neon_url(),
    reason="Set RUN_LIVE_NEON_TESTS=1 (with flask_backend/.env DATABASE_URL) to run live Neon tests.",
)
def test_live_neon_postgres_end_to_end():
    """Live Neon PostgreSQL connectivity, auth, sync deduplication, analytics, and FK integrity."""
    neon_url = _resolve_live_neon_url()
    temp_email = f"neon_probe_{uuid.uuid4().hex[:10]}@example.com"

    try:
        app = create_app(db_path=neon_url)
        app.config["TESTING"] = True
        with app.test_client() as client:
            h = client.get("/api/health")
            assert h.status_code == 200
            assert h.get_json()["database"] == "postgresql"

            # Signup & Login
            reg = client.post(
                "/api/auth/register",
                json={
                    "email": temp_email,
                    "password": "NeonPassword123",
                    "full_name": "Neon Probe User",
                    "preferred_shruti": "2 Kattai (D)",
                },
            )
            assert reg.status_code == 201
            reg_json = reg.get_json()
            token = reg_json["access_token"]
            uid = reg_json["user"]["id"]
            headers = {"Authorization": f"Bearer {token}"}

            bad_login = client.post(
                "/api/auth/login",
                json={"email": temp_email, "password": "WrongPassword"},
            )
            assert bad_login.status_code == 401

            good_login = client.post(
                "/api/auth/login",
                json={"email": temp_email, "password": "NeonPassword123"},
            )
            assert good_login.status_code == 200

            # Preferences PUT
            pref_res = client.put(
                "/api/user/preferences",
                headers=headers,
                json={"preferred_shruti": "5 Kattai (G)", "count_in_enabled": False},
            )
            assert pref_res.status_code == 200
            assert pref_res.get_json()["user"]["preferred_shruti"] == "5 Kattai (G)"

            # Sync session + duplicate protection
            sync_payload = {
                "sessions": [
                    {
                        "client_sync_id": f"neon-sync-{uuid.uuid4().hex[:8]}",
                        "timestamp": "2026-12-02T10:00:00Z",
                        "target_swara": "Pa",
                        "swara_variant": "Panchamam (P)",
                        "shruti": "5 Kattai (G)",
                        "target_hz": 587.99,
                        "detected_hz": 588.1,
                        "accuracy_percent": 98.5,
                        "pitch_diff_cents": 0.3,
                        "stability_std": 2.1,
                        "duration_sec": 3.0,
                        "result_label": "Excellent",
                        "feedback_message": "Steady Pa",
                        "audio_base64": base64.b64encode(b"RIFF_NEON_AUDIO").decode("ascii"),
                    }
                ]
            }
            s1 = client.post("/api/sessions/sync", headers=headers, json=sync_payload)
            assert s1.status_code == 200
            assert s1.get_json()["inserted_count"] == 1
            sid = s1.get_json()["sessions"][0]["id"]

            s2 = client.post("/api/sessions/sync", headers=headers, json=sync_payload)
            assert s2.status_code == 200
            assert s2.get_json()["inserted_count"] == 0

            aud = client.get(f"/api/sessions/{sid}/audio", headers=headers)
            assert aud.status_code == 200
            assert aud.data == b"RIFF_NEON_AUDIO"

            # Analytics & lesson upsert on live Neon
            stats = database.get_user_dashboard_stats(uid, db_path=neon_url)
            assert stats["total_sessions"] == 1
            prog = database.get_user_progress_data(uid, db_path=neon_url)
            assert len(prog["sessions"]) == 1
            weekly = database.get_weekly_practice_summary(uid, db_path=neon_url)
            assert weekly["sessions_this_week"] == 1
            assert database.mark_lesson_status(uid, "neon_lesson_1", "completed", 98.5, db_path=neon_url)

        # Verify preserved real migrated records remain intact
        with database.get_connection(neon_url) as conn:
            u_cnt = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            s_cnt = conn.execute("SELECT COUNT(*) AS c FROM practice_sessions").fetchone()["c"]
            assert u_cnt >= 2
            assert s_cnt >= 21
    finally:
        with database.get_connection(neon_url) as conn:
            conn.execute("DELETE FROM users WHERE email = ?", (temp_email,))
            conn.commit()
        database.close_pg_pools()
