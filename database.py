"""Database and authentication management for SwaraSadhana.

Provides unified persistence for both:
- Local SQLite (`data/swarasadhana.db`) for desktop Streamlit & isolated tests.
- Cloud Neon PostgreSQL (`DATABASE_URL` with SSL & psycopg connection pooling)
  for the Flask synchronization API.

Implements salted PBKDF2 password hashing and strict user-scoped analytics.
"""

import atexit
from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, List, Optional, Tuple, Union
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

try:
    import psycopg
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool

    _PSYCOPG_AVAILABLE = True
    _PG_INTEGRITY_ERROR: Tuple[type, ...] = (sqlite3.IntegrityError, psycopg.IntegrityError)
except ImportError:  # pragma: no cover - sqlite-only environments
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]
    ConnectionPool = None  # type: ignore[assignment]
    _PSYCOPG_AVAILABLE = False
    _PG_INTEGRITY_ERROR = (sqlite3.IntegrityError,)


DB_PATH = Path(__file__).parent / "data" / "swarasadhana.db"

_PG_POOL_LOCK = threading.Lock()
_PG_POOLS: Dict[Tuple[str, int], Any] = {}


def _reset_pg_pools_in_child() -> None:
    """Discard inherited parent ConnectionPool objects after POSIX fork() (Gunicorn workers)."""
    _PG_POOLS.clear()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_pg_pools_in_child)


def _is_pg_dsn(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower().startswith(("postgres://", "postgresql://"))


def _normalize_pg_url(raw_url: str) -> str:
    """Normalize PostgreSQL URL and enforce sslmode=require when unset (Neon SSL)."""
    clean = raw_url.strip()
    if clean.startswith("postgres://"):
        clean = "postgresql://" + clean[len("postgres://") :]

    parsed = urlparse(clean)
    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    host = (parsed.hostname or "").lower()
    if "sslmode" not in params and host not in ("localhost", "127.0.0.1", "::1"):
        params["sslmode"] = "require"
    new_query = urlencode(params)
    return urlunparse(parsed._replace(query=new_query))


def resolve_database_target(db_path: Optional[Union[Path, str]] = DB_PATH) -> Tuple[bool, str, Path]:
    """Determine whether operations target Neon PostgreSQL or local SQLite.

    Returns:
        (is_postgres, normalized_pg_url, sqlite_path)
    """
    if _is_pg_dsn(db_path):
        return True, _normalize_pg_url(str(db_path)), DB_PATH

    target_path = Path(db_path) if db_path is not None else DB_PATH

    if os.environ.get("SWARASADHANA_FORCE_SQLITE") == "1":
        return False, "", target_path

    # Explicit custom SQLite paths (e.g. pytest tmp_path DB files) always stay on SQLite.
    try:
        is_default_target = target_path.resolve() == DB_PATH.resolve()
    except Exception:
        is_default_target = str(target_path) == str(DB_PATH)

    if is_default_target:
        env_url = os.environ.get("DATABASE_URL", "").strip()
        if _is_pg_dsn(env_url):
            return True, _normalize_pg_url(env_url), target_path

    return False, "", target_path


def _translate_qmarks_to_percent(sql: str) -> str:
    """Convert SQLite `?` placeholders outside single-quoted string literals to `%s`."""
    out: List[str] = []
    in_quote = False
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(ch)
            if in_quote and i + 1 < n and sql[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            in_quote = not in_quote
        elif ch == "?" and not in_quote:
            out.append("%s")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _format_db_value(val: Any) -> Any:
    if isinstance(val, datetime):
        if val.tzinfo is not None:
            val = val.astimezone(timezone.utc).replace(tzinfo=None)
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, date):
        return val.isoformat()
    if isinstance(val, memoryview):
        return bytes(val)
    return val


def _normalize_row(row: Any) -> Dict[str, Any]:
    return {k: _format_db_value(v) for k, v in dict(row).items()}


def _normalize_timestamp_str(raw_ts: Optional[str]) -> Optional[str]:
    if not raw_ts:
        return None
    s = str(raw_ts).strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return s


def _get_pg_pool(pg_url: str) -> Any:
    if not _PSYCOPG_AVAILABLE:
        raise RuntimeError(
            "psycopg[binary,pool] is required for PostgreSQL/Neon connections. "
            "Install it via `pip install \"psycopg[binary,pool]>=3.2.0\"`."
        )
    with _PG_POOL_LOCK:
        key = (pg_url, os.getpid())
        pool = _PG_POOLS.get(key)
        if pool is None:
            pool = ConnectionPool(
                conninfo=pg_url,
                min_size=0,
                max_size=8,
                timeout=25.0,
                max_lifetime=300.0,
                max_idle=120.0,
                open=True,
                kwargs={"row_factory": dict_row, "connect_timeout": 10},
                check=ConnectionPool.check_connection,
            )
            _PG_POOLS[key] = pool
        return pool


def close_pg_pools() -> None:
    """Close cached PostgreSQL connection pools cleanly (useful in tests/shutdown)."""
    with _PG_POOL_LOCK:
        for pool in _PG_POOLS.values():
            try:
                pool.close()
            except Exception:
                pass
        _PG_POOLS.clear()


atexit.register(close_pg_pools)


class _PgCursorProxy:
    """Thin cursor wrapper exposing sqlite3-compatible `?` placeholder translation."""

    def __init__(self, pg_cursor: Any):
        self._cur = pg_cursor
        self._lastrowid: Optional[int] = None

    @property
    def rowcount(self) -> int:
        return int(self._cur.rowcount)

    @property
    def lastrowid(self) -> Optional[int]:
        return self._lastrowid

    def execute(self, sql: str, params: Any = None) -> "_PgCursorProxy":
        pg_sql = _translate_qmarks_to_percent(sql)
        if params is None:
            self._cur.execute(pg_sql)
        else:
            self._cur.execute(pg_sql, tuple(params) if not isinstance(params, (tuple, list)) else params)
        return self

    def fetchone(self) -> Optional[Dict[str, Any]]:
        row = self._cur.fetchone()
        if row is None:
            return None
        return dict(row)

    def fetchall(self) -> List[Dict[str, Any]]:
        rows = self._cur.fetchall()
        return [dict(r) for r in rows]


class _PgConnectionProxy:
    """Pooled PostgreSQL connection context matching sqlite3.Connection ergonomics."""

    is_postgres = True

    def __init__(self, pool: Any):
        self._pool = pool
        self._cm: Any = None
        self._conn: Any = None

    def __enter__(self) -> "_PgConnectionProxy":
        self._cm = self._pool.connection()
        self._conn = self._cm.__enter__()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._cm is not None:
            self._cm.__exit__(exc_type, exc_val, exc_tb)
            self._cm = None
            self._conn = None

    def cursor(self) -> _PgCursorProxy:
        return _PgCursorProxy(self._conn.cursor())

    def execute(self, sql: str, params: Any = None) -> _PgCursorProxy:
        return self.cursor().execute(sql, params)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if self._cm is not None:
            self._cm.__exit__(None, None, None)
            self._cm = None
            self._conn = None


def get_connection(db_path: Optional[Union[Path, str]] = DB_PATH) -> Union[sqlite3.Connection, _PgConnectionProxy]:
    """Create/borrow a database connection for Neon PostgreSQL or local SQLite."""
    is_pg, pg_url, sqlite_path = resolve_database_target(db_path)
    if is_pg:
        pool = _get_pg_pool(pg_url)
        return _PgConnectionProxy(pool)

    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(sqlite_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Optional[Union[Path, str]] = DB_PATH) -> None:
    """Initialize tables and indexes for either Neon PostgreSQL or local SQLite."""
    is_pg, _, _ = resolve_database_target(db_path)

    with get_connection(db_path) as conn:
        cursor = conn.cursor()

        if is_pg:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id BIGSERIAL PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    preferred_shruti TEXT DEFAULT '1 Kattai (C)',
                    avatar_icon TEXT DEFAULT '🎵',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS practice_sessions (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    target_swara TEXT NOT NULL,
                    swara_variant TEXT,
                    shruti TEXT NOT NULL,
                    target_hz DOUBLE PRECISION,
                    detected_hz DOUBLE PRECISION NOT NULL,
                    accuracy_percent DOUBLE PRECISION NOT NULL,
                    pitch_diff_cents DOUBLE PRECISION NOT NULL,
                    stability_std DOUBLE PRECISION NOT NULL,
                    duration_sec DOUBLE PRECISION NOT NULL,
                    result_label TEXT NOT NULL,
                    feedback_message TEXT,
                    audio_blob BYTEA,
                    client_sync_id TEXT
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_preferences (
                    user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    count_in_enabled INTEGER DEFAULT 1,
                    count_in_sound_enabled INTEGER DEFAULT 1,
                    default_octave TEXT DEFAULT 'Madhya Sthayi (Middle Octave)'
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS coaching_reports (
                    id BIGSERIAL PRIMARY KEY,
                    session_id BIGINT NOT NULL REFERENCES practice_sessions(id) ON DELETE CASCADE,
                    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    strengths TEXT NOT NULL,
                    improvements TEXT NOT NULL,
                    feedback TEXT NOT NULL,
                    recommended_exercise TEXT NOT NULL,
                    recommended_swara TEXT,
                    recommended_duration DOUBLE PRECISION,
                    comparison_text TEXT,
                    coaching_source TEXT DEFAULT 'Carnatic Expert Rule Coach',
                    report_json TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS lesson_progress (
                    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    lesson_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'completed',
                    best_accuracy DOUBLE PRECISION DEFAULT 0.0,
                    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, lesson_id)
                );
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_sessions_user_time
                ON practice_sessions(user_id, timestamp DESC);
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_sessions_user_swara
                ON practice_sessions(user_id, target_swara);
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_coaching_session_user
                ON coaching_reports(session_id, user_id);
            """)
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_user_client_sync
                ON practice_sessions(user_id, client_sync_id)
                WHERE client_sync_id IS NOT NULL;
            """)
            conn.commit()
            return

        # Local SQLite schema & backward-compatible migrations
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL,
                preferred_shruti TEXT DEFAULT '1 Kattai (C)',
                avatar_icon TEXT DEFAULT '🎵',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS practice_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                target_swara TEXT NOT NULL,
                swara_variant TEXT,
                shruti TEXT NOT NULL,
                target_hz REAL,
                detected_hz REAL NOT NULL,
                accuracy_percent REAL NOT NULL,
                pitch_diff_cents REAL NOT NULL,
                stability_std REAL NOT NULL,
                duration_sec REAL NOT NULL,
                result_label TEXT NOT NULL,
                feedback_message TEXT,
                audio_blob BLOB
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_preferences (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                count_in_enabled INTEGER DEFAULT 1,
                count_in_sound_enabled INTEGER DEFAULT 1,
                default_octave TEXT DEFAULT 'Madhya Sthayi (Middle Octave)'
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS coaching_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL REFERENCES practice_sessions(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                strengths TEXT NOT NULL,
                improvements TEXT NOT NULL,
                feedback TEXT NOT NULL,
                recommended_exercise TEXT NOT NULL,
                recommended_swara TEXT,
                recommended_duration REAL,
                comparison_text TEXT,
                coaching_source TEXT DEFAULT 'Carnatic Expert Rule Coach',
                report_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        try:
            cursor.execute("ALTER TABLE coaching_reports ADD COLUMN report_json TEXT;")
        except Exception:
            pass

        try:
            cursor.execute(
                """
                SELECT id, strengths, improvements, feedback, recommended_exercise,
                       recommended_swara, recommended_duration, comparison_text, coaching_source
                FROM coaching_reports
                WHERE report_json IS NULL
                """
            )
            unmigrated = cursor.fetchall()
            for row in unmigrated:
                w_well = [
                    s.strip().lstrip("•-* ").strip()
                    for s in (row["strengths"] or "").split("\n")
                    if s.strip().lstrip("•-* ").strip()
                ]
                w_improve = [
                    s.strip().lstrip("•-* ").strip()
                    for s in (row["improvements"] or "").split("\n")
                    if s.strip().lstrip("•-* ").strip()
                ]
                swara_val = row["recommended_swara"] or "Sa"
                dur_val = float(row["recommended_duration"] or 5.0)
                ex_desc = row["recommended_exercise"] or f"Practise holding {swara_val} steadily."
                struct_json = json.dumps({
                    "progress_insight": row["comparison_text"] or "",
                    "what_you_did_well": w_well,
                    "what_needs_improvement": w_improve,
                    "personalized_feedback": row["feedback"] or "",
                    "next_exercise": {
                        "title": f"Practise {swara_val} Stability",
                        "description": ex_desc,
                        "target_swara": swara_val,
                        "duration_seconds": dur_val,
                    },
                    "coaching_source": row["coaching_source"] or "Carnatic Expert Rule Coach",
                })
                cursor.execute(
                    "UPDATE coaching_reports SET report_json = ? WHERE id = ?",
                    (struct_json, row["id"]),
                )
        except Exception:
            pass

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS lesson_progress (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                lesson_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'completed',
                best_accuracy REAL DEFAULT 0.0,
                completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, lesson_id)
            );
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_sessions_user_time
            ON practice_sessions(user_id, timestamp DESC);
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_sessions_user_swara
            ON practice_sessions(user_id, target_swara);
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_coaching_session_user
            ON coaching_reports(session_id, user_id);
        """)
        try:
            cursor.execute("ALTER TABLE practice_sessions ADD COLUMN client_sync_id TEXT;")
        except Exception:
            pass
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_sessions_user_client_sync
            ON practice_sessions(user_id, client_sync_id)
            WHERE client_sync_id IS NOT NULL;
        """)
        conn.commit()


# -----------------------------------------------------------------------------
# Password Security (Salted PBKDF2-HMAC-SHA256)
# -----------------------------------------------------------------------------
def hash_password(password: str) -> str:
    """Hash password using PBKDF2-HMAC-SHA256 with a unique 16-byte salt."""
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
    return f"{salt.hex()}${key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against stored salt$hash string using constant-time comparison."""
    if not stored_hash or "$" not in stored_hash:
        return False
    try:
        salt_hex, key_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected_key = bytes.fromhex(key_hex)
        computed_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
        return hmac.compare_digest(expected_key, computed_key)
    except Exception:
        return False


# -----------------------------------------------------------------------------
# User Authentication & Profile Operations
# -----------------------------------------------------------------------------
def create_user(
    email: str,
    password: str,
    full_name: str,
    preferred_shruti: str = "1 Kattai (C)",
    avatar_icon: str = "🎵",
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Create a new user account."""
    clean_email = email.strip().lower()
    clean_name = full_name.strip()

    if not clean_email or "@" not in clean_email or "." not in clean_email:
        return False, "Please enter a valid email address.", None
    if len(password) < 6:
        return False, "Password must be at least 6 characters long.", None
    if not clean_name:
        return False, "Please enter your name.", None

    pwd_hash = hash_password(password)
    is_pg, _, _ = resolve_database_target(db_path)

    try:
        with get_connection(db_path) as conn:
            cursor = conn.cursor()
            if is_pg:
                cursor.execute(
                    """
                    INSERT INTO users (email, password_hash, full_name, preferred_shruti, avatar_icon)
                    VALUES (?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    (clean_email, pwd_hash, clean_name, preferred_shruti, avatar_icon),
                )
                user_id = int(cursor.fetchone()["id"])
            else:
                cursor.execute(
                    """
                    INSERT INTO users (email, password_hash, full_name, preferred_shruti, avatar_icon)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (clean_email, pwd_hash, clean_name, preferred_shruti, avatar_icon),
                )
                user_id = int(cursor.lastrowid)

            cursor.execute(
                """
                INSERT INTO user_preferences (user_id, count_in_enabled, count_in_sound_enabled, default_octave)
                VALUES (?, 1, 1, 'Madhya Sthayi (Middle Octave)')
                """,
                (user_id,),
            )
            conn.commit()

            user_data = {
                "id": user_id,
                "email": clean_email,
                "full_name": clean_name,
                "preferred_shruti": preferred_shruti,
                "avatar_icon": avatar_icon,
            }
            return True, "Account created successfully!", user_data
    except _PG_INTEGRITY_ERROR:
        return False, "An account with this email already exists. Please log in.", None
    except Exception as exc:
        return False, f"Registration failed: {str(exc)}", None


def authenticate_user(
    email: str,
    password: str,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Authenticate user with email and password."""
    clean_email = email.strip().lower()
    if not clean_email or not password:
        return False, "Please provide both email and password.", None

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, password_hash, full_name, preferred_shruti, avatar_icon FROM users WHERE email = ?",
            (clean_email,),
        )
        row = cursor.fetchone()

        if not row:
            return False, "Invalid email or password.", None

        if not verify_password(password, row["password_hash"]):
            return False, "Invalid email or password.", None

        user_data = {
            "id": int(row["id"]),
            "email": row["email"],
            "full_name": row["full_name"],
            "preferred_shruti": row["preferred_shruti"],
            "avatar_icon": row["avatar_icon"],
        }
        return True, "Login successful!", user_data


def reset_password(
    email: str,
    new_password: str,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Tuple[bool, str]:
    """Reset password for an existing account."""
    clean_email = email.strip().lower()
    if len(new_password) < 6:
        return False, "New password must be at least 6 characters."

    pwd_hash = hash_password(new_password)
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET password_hash = ? WHERE email = ?", (pwd_hash, clean_email))
        if cursor.rowcount > 0:
            conn.commit()
            return True, "Password has been successfully updated. You may now log in."
        return False, "No account was found with that email address."


def get_user_by_id(user_id: int, db_path: Optional[Union[Path, str]] = DB_PATH) -> Optional[Dict[str, Any]]:
    """Retrieve user details by ID."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, full_name, preferred_shruti, avatar_icon, created_at FROM users WHERE id = ?",
            (user_id,),
        )
        row = cursor.fetchone()
        return _normalize_row(row) if row else None


def update_user_profile(
    user_id: int,
    full_name: str,
    preferred_shruti: str,
    avatar_icon: str,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> bool:
    """Update user's profile details."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE users
            SET full_name = ?, preferred_shruti = ?, avatar_icon = ?
            WHERE id = ?
            """,
            (full_name.strip(), preferred_shruti, avatar_icon, user_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def get_user_preferences(user_id: int, db_path: Optional[Union[Path, str]] = DB_PATH) -> Dict[str, Any]:
    """Get practice preferences for user."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT count_in_enabled, count_in_sound_enabled, default_octave FROM user_preferences WHERE user_id = ?",
            (user_id,),
        )
        row = cursor.fetchone()
        if row:
            return {
                "count_in_enabled": bool(row["count_in_enabled"]),
                "count_in_sound_enabled": bool(row["count_in_sound_enabled"]),
                "default_octave": str(row["default_octave"]),
            }
        return {
            "count_in_enabled": True,
            "count_in_sound_enabled": True,
            "default_octave": "Madhya Sthayi (Middle Octave)",
        }


def update_user_preferences(
    user_id: int,
    count_in_enabled: bool,
    count_in_sound_enabled: bool,
    default_octave: str,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> bool:
    """Save user practice preferences."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO user_preferences (user_id, count_in_enabled, count_in_sound_enabled, default_octave)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                count_in_enabled = excluded.count_in_enabled,
                count_in_sound_enabled = excluded.count_in_sound_enabled,
                default_octave = excluded.default_octave
            """,
            (user_id, int(count_in_enabled), int(count_in_sound_enabled), default_octave),
        )
        conn.commit()
        return True


# -----------------------------------------------------------------------------
# Practice Sessions & History Management
# -----------------------------------------------------------------------------
def save_practice_session(
    user_id: int,
    target_swara: str,
    swara_variant: Optional[str],
    shruti: str,
    target_hz: Optional[float],
    detected_hz: float,
    accuracy_percent: float,
    pitch_diff_cents: float,
    stability_std: float,
    duration_sec: float,
    result_label: str,
    feedback_message: Optional[str] = None,
    audio_bytes: Optional[bytes] = None,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> int:
    """Persist a completed practice session for an authenticated user."""
    is_pg, _, _ = resolve_database_target(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        sql_returning = " RETURNING id" if is_pg else ""
        cursor.execute(
            f"""
            INSERT INTO practice_sessions (
                user_id, target_swara, swara_variant, shruti, target_hz,
                detected_hz, accuracy_percent, pitch_diff_cents, stability_std,
                duration_sec, result_label, feedback_message, audio_blob
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?){sql_returning}
            """,
            (
                user_id,
                target_swara,
                swara_variant or "",
                shruti,
                target_hz,
                detected_hz,
                accuracy_percent,
                pitch_diff_cents,
                stability_std,
                duration_sec,
                result_label,
                feedback_message or "",
                audio_bytes,
            ),
        )
        new_id = int(cursor.fetchone()["id"]) if is_pg else int(cursor.lastrowid)
        conn.commit()
        return new_id


def save_or_sync_practice_session(
    user_id: int,
    target_swara: str,
    swara_variant: Optional[str],
    shruti: str,
    target_hz: Optional[float],
    detected_hz: float,
    accuracy_percent: float,
    pitch_diff_cents: float,
    stability_std: float,
    duration_sec: float,
    result_label: str,
    feedback_message: Optional[str] = None,
    audio_bytes: Optional[bytes] = None,
    client_sync_id: Optional[str] = None,
    timestamp: Optional[str] = None,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Tuple[int, bool]:
    """Insert a practice session idempotently using client_sync_id. Returns (session_id, inserted)."""
    is_pg, _, _ = resolve_database_target(db_path)
    norm_ts = _normalize_timestamp_str(timestamp)

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        if client_sync_id:
            cursor.execute(
                "SELECT id FROM practice_sessions WHERE user_id = ? AND client_sync_id = ?",
                (user_id, client_sync_id),
            )
            existing = cursor.fetchone()
            if existing:
                return int(existing["id"]), False

        cols = [
            "user_id",
            *(["timestamp"] if norm_ts else []),
            "target_swara",
            "swara_variant",
            "shruti",
            "target_hz",
            "detected_hz",
            "accuracy_percent",
            "pitch_diff_cents",
            "stability_std",
            "duration_sec",
            "result_label",
            "feedback_message",
            "audio_blob",
            "client_sync_id",
        ]
        vals: List[Any] = [
            user_id,
            *([norm_ts] if norm_ts else []),
            target_swara,
            swara_variant or "",
            shruti,
            target_hz,
            detected_hz,
            accuracy_percent,
            pitch_diff_cents,
            stability_std,
            duration_sec,
            result_label,
            feedback_message or "",
            audio_bytes,
            client_sync_id,
        ]
        placeholders = ", ".join(["?"] * len(vals))
        col_sql = ", ".join(cols)

        if is_pg:
            conflict_clause = (
                " ON CONFLICT (user_id, client_sync_id) WHERE client_sync_id IS NOT NULL DO NOTHING"
                if client_sync_id
                else ""
            )
            cursor.execute(
                f"INSERT INTO practice_sessions ({col_sql}) VALUES ({placeholders}){conflict_clause} RETURNING id",
                vals,
            )
            inserted_row = cursor.fetchone()
            if inserted_row:
                conn.commit()
                return int(inserted_row["id"]), True

            # Concurrent sync inserted first; fetch existing id cleanly
            cursor.execute(
                "SELECT id FROM practice_sessions WHERE user_id = ? AND client_sync_id = ?",
                (user_id, client_sync_id),
            )
            existing = cursor.fetchone()
            conn.commit()
            return int(existing["id"]), False

        cursor.execute(
            f"INSERT INTO practice_sessions ({col_sql}) VALUES ({placeholders})",
            vals,
        )
        conn.commit()
        return int(cursor.lastrowid), True


def get_user_practice_sessions(
    user_id: int,
    swara_filter: Optional[str] = None,
    limit: Optional[int] = None,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> List[Dict[str, Any]]:
    """Retrieve practice sessions filtered strictly by authenticated user ID."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        query = """
            SELECT id, user_id, timestamp, target_swara, swara_variant, shruti,
                   target_hz, detected_hz, accuracy_percent, pitch_diff_cents,
                   stability_std, duration_sec, result_label, feedback_message,
                   (audio_blob IS NOT NULL) AS has_audio
            FROM practice_sessions
            WHERE user_id = ?
        """
        params: List[Any] = [user_id]

        if swara_filter and swara_filter != "All Swaras":
            query += " AND (target_swara = ? OR swara_variant LIKE ?)"
            params.extend([swara_filter, f"%{swara_filter}%"])

        query += " ORDER BY timestamp DESC"

        if limit and limit > 0:
            query += " LIMIT ?"
            params.append(limit)

        cursor.execute(query, params)
        rows = cursor.fetchall()
        return [_normalize_row(r) for r in rows]


def get_practice_session_audio(
    session_id: int,
    user_id: int,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Optional[bytes]:
    """Safely fetch audio blob for a session, strictly verifying ownership."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT audio_blob FROM practice_sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        )
        row = cursor.fetchone()
        if row and row["audio_blob"] is not None:
            return bytes(row["audio_blob"])
        return None


def delete_practice_session(
    session_id: int,
    user_id: int,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> bool:
    """Delete a practice session strictly verifying ownership."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM practice_sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        )
        conn.commit()
        return cursor.rowcount > 0


# -----------------------------------------------------------------------------
# AI Coaching Reports Management (Preserved for Legacy DB & Test Compatibility)
# -----------------------------------------------------------------------------
def save_coaching_report(
    session_id: int,
    user_id: int,
    strengths: str,
    improvements: str,
    feedback: str,
    recommended_exercise: str,
    recommended_swara: Optional[str] = None,
    recommended_duration: Optional[float] = None,
    comparison_text: Optional[str] = None,
    coaching_source: str = "Carnatic Expert Rule Coach",
    report_json: Optional[str] = None,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> int:
    """Save an AI or rule-based coaching report linked to a practice session."""
    is_pg, _, _ = resolve_database_target(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        sql_returning = " RETURNING id" if is_pg else ""
        cursor.execute(
            f"""
            INSERT INTO coaching_reports (
                session_id, user_id, strengths, improvements, feedback,
                recommended_exercise, recommended_swara, recommended_duration,
                comparison_text, coaching_source, report_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?){sql_returning}
            """,
            (
                session_id,
                user_id,
                strengths.strip(),
                improvements.strip(),
                feedback.strip(),
                recommended_exercise.strip(),
                (recommended_swara or "").strip(),
                recommended_duration,
                (comparison_text or "").strip(),
                coaching_source,
                report_json,
            ),
        )
        new_id = int(cursor.fetchone()["id"]) if is_pg else int(cursor.lastrowid)
        conn.commit()
        return new_id


def get_coaching_report_by_session(
    session_id: int,
    user_id: int,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Optional[Dict[str, Any]]:
    """Fetch coaching report for a practice session, strictly scoped by user ID."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, session_id, user_id, strengths, improvements, feedback,
                   recommended_exercise, recommended_swara, recommended_duration,
                   comparison_text, coaching_source, report_json, created_at
            FROM coaching_reports
            WHERE session_id = ? AND user_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (session_id, user_id),
        )
        row = cursor.fetchone()
        if not row:
            return None

        result = _normalize_row(row)

        if result.get("report_json"):
            try:
                struct_data = json.loads(result["report_json"])
                result["progress_insight"] = struct_data.get("progress_insight", result.get("comparison_text", ""))
                result["what_you_did_well"] = struct_data.get("what_you_did_well", [])
                result["what_needs_improvement"] = struct_data.get("what_needs_improvement", [])
                result["personalized_feedback"] = struct_data.get("personalized_feedback", result.get("feedback", ""))
                result["next_exercise"] = struct_data.get("next_exercise", {
                    "title": f"Practise {result.get('recommended_swara', 'Sa')} Stability",
                    "description": result.get("recommended_exercise", ""),
                    "target_swara": result.get("recommended_swara", "Sa"),
                    "duration_seconds": float(result.get("recommended_duration") or 5.0),
                })
                result["coaching_source"] = struct_data.get(
                    "coaching_source", result.get("coaching_source", "Carnatic Expert Rule Coach")
                )
                return result
            except Exception:
                pass

        w_well = [
            s.strip().lstrip("•-* ").strip()
            for s in (result.get("strengths") or "").split("\n")
            if s.strip().lstrip("•-* ").strip()
        ]
        w_improve = [
            s.strip().lstrip("•-* ").strip()
            for s in (result.get("improvements") or "").split("\n")
            if s.strip().lstrip("•-* ").strip()
        ]
        swara_val = result.get("recommended_swara") or "Sa"
        dur_val = float(result.get("recommended_duration") or 5.0)
        ex_desc = result.get("recommended_exercise") or f"Practise holding {swara_val} steadily."

        result["progress_insight"] = result.get("comparison_text") or ""
        result["what_you_did_well"] = w_well
        result["what_needs_improvement"] = w_improve
        result["personalized_feedback"] = result.get("feedback") or ""
        result["next_exercise"] = {
            "title": f"Practise {swara_val} Stability",
            "description": ex_desc,
            "target_swara": swara_val,
            "duration_seconds": dur_val,
        }
        return result


def get_last_user_practice_session(
    user_id: int,
    exclude_session_id: Optional[int] = None,
    target_swara: Optional[str] = None,
    shruti: Optional[str] = None,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Optional[Dict[str, Any]]:
    """Retrieve the most recent successful practice session for comparison, matching swara and shruti."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        query = """
            SELECT id, user_id, timestamp, target_swara, swara_variant, shruti,
                   target_hz, detected_hz, accuracy_percent, pitch_diff_cents,
                   stability_std, duration_sec, result_label, feedback_message
            FROM practice_sessions
            WHERE user_id = ?
        """
        params: List[Any] = [user_id]
        if exclude_session_id is not None:
            query += " AND id != ?"
            params.append(exclude_session_id)
        if target_swara:
            query += " AND target_swara = ?"
            params.append(target_swara)
        if shruti:
            query += " AND shruti = ?"
            params.append(shruti)

        query += " ORDER BY timestamp DESC, id DESC LIMIT 1"
        cursor.execute(query, params)
        row = cursor.fetchone()
        return _normalize_row(row) if row else None


# -----------------------------------------------------------------------------
# Dashboard & Progress Analytics
# -----------------------------------------------------------------------------
def get_user_dashboard_stats(user_id: int, db_path: Optional[Union[Path, str]] = DB_PATH) -> Dict[str, Any]:
    """Calculate aggregated stats for user's personal dashboard."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                COUNT(*) as total_sessions,
                AVG(accuracy_percent) as avg_accuracy,
                MAX(accuracy_percent) as best_accuracy,
                SUM(duration_sec) as total_duration
            FROM practice_sessions
            WHERE user_id = ?
            """,
            (user_id,),
        )
        agg = cursor.fetchone()

        total_sessions = int(agg["total_sessions"] or 0)
        avg_acc = round(float(agg["avg_accuracy"] or 0.0), 1)
        best_acc = round(float(agg["best_accuracy"] or 0.0), 1)
        total_duration = round(float(agg["total_duration"] or 0.0), 1)

        cursor.execute(
            """
            SELECT DISTINCT DATE(timestamp) as practice_date
            FROM practice_sessions
            WHERE user_id = ?
            ORDER BY practice_date DESC
            """,
            (user_id,),
        )
        dates = [str(_format_db_value(r["practice_date"]))[:10] for r in cursor.fetchall() if r["practice_date"] is not None]

        streak = 0
        if dates:
            today_str = datetime.now().date().isoformat()
            yesterday_str = (datetime.now().date() - timedelta(days=1)).isoformat()

            if dates[0] == today_str or dates[0] == yesterday_str:
                streak = 1
                curr_date = datetime.fromisoformat(dates[0]).date()
                for d_str in dates[1:]:
                    d = datetime.fromisoformat(d_str).date()
                    if d == curr_date - timedelta(days=1):
                        streak += 1
                        curr_date = d
                    else:
                        break

        if total_duration < 60:
            duration_str = f"{int(total_duration)}s"
        elif total_duration < 3600:
            duration_str = f"{int(total_duration // 60)}m {int(total_duration % 60)}s"
        else:
            hours = total_duration / 3600
            duration_str = f"{hours:.1f}h"

        return {
            "total_sessions": total_sessions,
            "avg_accuracy": avg_acc,
            "best_accuracy": best_acc,
            "total_practice_time_str": duration_str,
            "total_duration_sec": total_duration,
            "current_streak_days": streak,
        }


def get_user_progress_data(user_id: int, db_path: Optional[Union[Path, str]] = DB_PATH) -> Dict[str, Any]:
    """Retrieve structured progress data for charts and mastery insights."""
    is_pg, _, _ = resolve_database_target(db_path)

    with get_connection(db_path) as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT id, timestamp, target_swara, accuracy_percent, pitch_diff_cents, stability_std
            FROM practice_sessions
            WHERE user_id = ?
            ORDER BY timestamp ASC
            """,
            (user_id,),
        )
        sessions = [_normalize_row(r) for r in cursor.fetchall()]

        if is_pg:
            week_expr = "TO_CHAR(timestamp, 'YYYY-\"W\"WW')"
            month_expr = "TO_CHAR(timestamp, 'YYYY-MM')"
        else:
            week_expr = "strftime('%Y-W%W', timestamp)"
            month_expr = "strftime('%Y-%m', timestamp)"

        cursor.execute(
            f"""
            SELECT {week_expr} as week_num,
                   AVG(accuracy_percent) as avg_acc,
                   COUNT(*) as session_count
            FROM practice_sessions
            WHERE user_id = ?
            GROUP BY week_num
            ORDER BY week_num ASC
            """,
            (user_id,),
        )
        weekly = [_normalize_row(r) for r in cursor.fetchall()]

        cursor.execute(
            f"""
            SELECT {month_expr} as month_name,
                   AVG(accuracy_percent) as avg_acc,
                   COUNT(*) as session_count
            FROM practice_sessions
            WHERE user_id = ?
            GROUP BY month_name
            ORDER BY month_name ASC
            """,
            (user_id,),
        )
        monthly = [_normalize_row(r) for r in cursor.fetchall()]

        cursor.execute(
            """
            SELECT target_swara,
                   AVG(accuracy_percent) as avg_acc,
                   COUNT(*) as session_count
            FROM practice_sessions
            WHERE user_id = ?
            GROUP BY target_swara
            ORDER BY avg_acc DESC
            """,
            (user_id,),
        )
        swara_rows = cursor.fetchall()

        swaras_mastered = []
        swaras_needing_improvement = []
        for r in swara_rows:
            swara_name = r["target_swara"]
            avg_acc = round(float(r["avg_acc"]), 1)
            count = int(r["session_count"])
            if avg_acc >= 85.0 and count >= 2:
                swaras_mastered.append({"swara": swara_name, "accuracy": avg_acc, "count": count})
            elif avg_acc < 75.0:
                swaras_needing_improvement.append({"swara": swara_name, "accuracy": avg_acc, "count": count})

        return {
            "sessions": sessions,
            "weekly": weekly,
            "monthly": monthly,
            "swaras_mastered": swaras_mastered,
            "swaras_needing_improvement": swaras_needing_improvement,
        }


# -----------------------------------------------------------------------------
# Curriculum, Milestones & Weekly Insights
# -----------------------------------------------------------------------------
def mark_lesson_status(
    user_id: int,
    lesson_id: str,
    status: str = "completed",
    best_accuracy: float = 0.0,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> bool:
    """Persist lesson or raga-node completion for a user."""
    is_pg, _, _ = resolve_database_target(db_path)
    best_expr = (
        "GREATEST(lesson_progress.best_accuracy, EXCLUDED.best_accuracy)"
        if is_pg
        else "MAX(lesson_progress.best_accuracy, excluded.best_accuracy)"
    )

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            INSERT INTO lesson_progress (user_id, lesson_id, status, best_accuracy, completed_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, lesson_id) DO UPDATE SET
                status = excluded.status,
                best_accuracy = {best_expr},
                completed_at = CURRENT_TIMESTAMP
            """,
            (user_id, lesson_id, status, float(best_accuracy)),
        )
        conn.commit()
        return True


def remove_lesson_completion(
    user_id: int,
    lesson_id: str,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> bool:
    """Toggle/remove a completed lesson marker for a user."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM lesson_progress WHERE user_id = ? AND lesson_id = ?",
            (user_id, lesson_id),
        )
        conn.commit()
        return cursor.rowcount > 0


def get_user_lesson_progress(
    user_id: int,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Dict[str, Dict[str, Any]]:
    """Return mapping of lesson_id -> progress details for an authenticated user."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT lesson_id, status, best_accuracy, completed_at FROM lesson_progress WHERE user_id = ?",
            (user_id,),
        )
        return {r["lesson_id"]: _normalize_row(r) for r in cursor.fetchall()}


def get_weekly_practice_summary(
    user_id: int,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> Dict[str, Any]:
    """Compute last-7-days session count, minutes, and average accuracy."""
    is_pg, _, _ = resolve_database_target(db_path)
    cutoff_dt = datetime.now() - timedelta(days=7)
    cutoff_arg: Any = cutoff_dt if is_pg else cutoff_dt.strftime("%Y-%m-%d %H:%M:%S")

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT COUNT(*) as cnt,
                   COALESCE(AVG(accuracy_percent), 0.0) as avg_acc,
                   COALESCE(SUM(duration_sec), 0.0) as dur_sec
            FROM practice_sessions
            WHERE user_id = ? AND timestamp >= ?
            """,
            (user_id, cutoff_arg),
        )
        row = cursor.fetchone()
        cnt = int(row["cnt"] or 0)
        avg_acc = round(float(row["avg_acc"] or 0.0), 1)
        dur_sec = float(row["dur_sec"] or 0.0)

        cursor.execute(
            """
            SELECT COUNT(DISTINCT DATE(timestamp)) as active_days
            FROM practice_sessions
            WHERE user_id = ? AND timestamp >= ?
            """,
            (user_id, cutoff_arg),
        )
        active_days = int(cursor.fetchone()["active_days"] or 0)
        return {
            "sessions_this_week": cnt,
            "weekly_avg_accuracy": avg_acc,
            "weekly_duration_min": round(dur_sec / 60.0, 1),
            "active_days_7d": active_days,
        }


def get_user_milestones(
    user_id: int,
    db_path: Optional[Union[Path, str]] = DB_PATH,
) -> List[Dict[str, Any]]:
    """Compute real learning milestones and achievement status from user practice history."""
    stats = get_user_dashboard_stats(user_id, db_path=db_path)
    progress = get_user_progress_data(user_id, db_path=db_path)
    lessons = get_user_lesson_progress(user_id, db_path=db_path)

    total_sessions = stats["total_sessions"]
    best_acc = stats["best_accuracy"]
    streak = stats["current_streak_days"]
    mastered_count = len(progress.get("swaras_mastered", []))
    completed_lessons = sum(1 for v in lessons.values() if v.get("status") == "completed")

    return [
        {
            "id": "first_swara",
            "title": "First Sustained Swara",
            "description": "Complete your very first swara pitch evaluation.",
            "unlocked": total_sessions >= 1,
            "progress_text": f"{min(total_sessions, 1)}/1 session",
        },
        {
            "id": "steady_pitch",
            "title": "Shruti Precision (90%+)",
            "description": "Achieve 90% or higher pitch accuracy in a vocal take.",
            "unlocked": best_acc >= 90.0,
            "progress_text": f"{best_acc:.1f}% / 90.0%",
        },
        {
            "id": "dedicated_riyaz",
            "title": "Consistent Sadhana (3-Day Streak)",
            "description": "Practice for 3 consecutive days.",
            "unlocked": streak >= 3,
            "progress_text": f"{min(streak, 3)}/3 days",
        },
        {
            "id": "swara_master",
            "title": "Sapta Swara Foundation",
            "description": "Master 3 or more swaras at ≥85% accuracy.",
            "unlocked": mastered_count >= 3,
            "progress_text": f"{min(mastered_count, 3)}/3 swaras",
        },
        {
            "id": "curriculum_scholar",
            "title": "Lesson Scholar",
            "description": "Complete at least 3 structured Carnatic lessons.",
            "unlocked": completed_lessons >= 3,
            "progress_text": f"{min(completed_lessons, 3)}/3 lessons",
        },
    ]


# Initialize default DB on import cleanly
init_db()
