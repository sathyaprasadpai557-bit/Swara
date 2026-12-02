"""Database and authentication management for SwaraSadhana.

Provides SQLite persistence for users, practice sessions, preferences,
and user-scoped progress analytics. Implements secure PBKDF2 password
hashing with random salts.
"""

from datetime import datetime, timedelta
import hashlib
import hmac
import os
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional, Tuple


DB_PATH = Path(__file__).parent / "data" / "swarasadhana.db"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Create and return a database connection with row factory enabled."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Initialize database tables for users, practice sessions, and preferences."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()

        # Users table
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

        # Practice Sessions table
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

        # User Preferences table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_preferences (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                count_in_enabled INTEGER DEFAULT 1,
                count_in_sound_enabled INTEGER DEFAULT 1,
                default_octave TEXT DEFAULT 'Madhya Sthayi (Middle Octave)'
            );
        """)

        # AI Coaching Reports table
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

        # Add report_json column to coaching_reports if it doesn't already exist
        try:
            cursor.execute("ALTER TABLE coaching_reports ADD COLUMN report_json TEXT;")
        except Exception:
            pass

        # Migrate any existing unstructured coaching reports into structured JSON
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

        # Lesson & Raga Journey Progress table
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

        # Create indexes for fast user-scoped queries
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

        # Non-breaking client_sync_id column for offline-to-cloud deduplication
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
    db_path: Path = DB_PATH
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Create a new user account.
    
    Returns:
        (success, message, user_dict_or_none)
    """
    clean_email = email.strip().lower()
    clean_name = full_name.strip()

    if not clean_email or "@" not in clean_email or "." not in clean_email:
        return False, "Please enter a valid email address.", None
    if len(password) < 6:
        return False, "Password must be at least 6 characters long.", None
    if not clean_name:
        return False, "Please enter your name.", None

    pwd_hash = hash_password(password)

    try:
        with get_connection(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO users (email, password_hash, full_name, preferred_shruti, avatar_icon)
                VALUES (?, ?, ?, ?, ?)
                """,
                (clean_email, pwd_hash, clean_name, preferred_shruti, avatar_icon)
            )
            user_id = cursor.lastrowid

            # Initialize default user preferences
            cursor.execute(
                """
                INSERT INTO user_preferences (user_id, count_in_enabled, count_in_sound_enabled, default_octave)
                VALUES (?, 1, 1, 'Madhya Sthayi (Middle Octave)')
                """,
                (user_id,)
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
    except sqlite3.IntegrityError:
        return False, "An account with this email already exists. Please log in.", None
    except Exception as exc:
        return False, f"Registration failed: {str(exc)}", None


def authenticate_user(
    email: str,
    password: str,
    db_path: Path = DB_PATH
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Authenticate user with email and password.
    
    Returns:
        (success, message, user_dict_or_none)
    """
    clean_email = email.strip().lower()
    if not clean_email or not password:
        return False, "Please provide both email and password.", None

    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, password_hash, full_name, preferred_shruti, avatar_icon FROM users WHERE email = ?",
            (clean_email,)
        )
        row = cursor.fetchone()

        if not row:
            return False, "Invalid email or password.", None

        if not verify_password(password, row["password_hash"]):
            return False, "Invalid email or password.", None

        user_data = {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "preferred_shruti": row["preferred_shruti"],
            "avatar_icon": row["avatar_icon"],
        }
        return True, "Login successful!", user_data


def reset_password(
    email: str,
    new_password: str,
    db_path: Path = DB_PATH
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


def get_user_by_id(user_id: int, db_path: Path = DB_PATH) -> Optional[Dict[str, Any]]:
    """Retrieve user details by ID."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, full_name, preferred_shruti, avatar_icon, created_at FROM users WHERE id = ?",
            (user_id,)
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def update_user_profile(
    user_id: int,
    full_name: str,
    preferred_shruti: str,
    avatar_icon: str,
    db_path: Path = DB_PATH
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
            (full_name.strip(), preferred_shruti, avatar_icon, user_id)
        )
        conn.commit()
        return cursor.rowcount > 0


def get_user_preferences(user_id: int, db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Get practice preferences for user."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT count_in_enabled, count_in_sound_enabled, default_octave FROM user_preferences WHERE user_id = ?",
            (user_id,)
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
    db_path: Path = DB_PATH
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
            (user_id, int(count_in_enabled), int(count_in_sound_enabled), default_octave)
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
    db_path: Path = DB_PATH
) -> int:
    """Persist a completed practice session for an authenticated user."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO practice_sessions (
                user_id, target_swara, swara_variant, shruti, target_hz,
                detected_hz, accuracy_percent, pitch_diff_cents, stability_std,
                duration_sec, result_label, feedback_message, audio_blob
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            )
        )
        conn.commit()
        return cursor.lastrowid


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
    db_path: Path = DB_PATH,
) -> Tuple[int, bool]:
    """Insert a practice session idempotently using client_sync_id. Returns (session_id, inserted)."""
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

        if timestamp:
            cursor.execute(
                """
                INSERT INTO practice_sessions (
                    user_id, timestamp, target_swara, swara_variant, shruti, target_hz,
                    detected_hz, accuracy_percent, pitch_diff_cents, stability_std,
                    duration_sec, result_label, feedback_message, audio_blob, client_sync_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    timestamp,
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
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO practice_sessions (
                    user_id, target_swara, swara_variant, shruti, target_hz,
                    detected_hz, accuracy_percent, pitch_diff_cents, stability_std,
                    duration_sec, result_label, feedback_message, audio_blob, client_sync_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    client_sync_id,
                ),
            )
        conn.commit()
        return int(cursor.lastrowid), True


def get_user_practice_sessions(
    user_id: int,
    swara_filter: Optional[str] = None,
    limit: Optional[int] = None,
    db_path: Path = DB_PATH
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
        return [dict(r) for r in rows]


def get_practice_session_audio(
    session_id: int,
    user_id: int,
    db_path: Path = DB_PATH
) -> Optional[bytes]:
    """Safely fetch audio blob for a session, strictly verifying ownership."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT audio_blob FROM practice_sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id)
        )
        row = cursor.fetchone()
        if row and row["audio_blob"]:
            return bytes(row["audio_blob"])
        return None


def delete_practice_session(
    session_id: int,
    user_id: int,
    db_path: Path = DB_PATH
) -> bool:
    """Delete a practice session strictly verifying ownership."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM practice_sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id)
        )
        conn.commit()
        return cursor.rowcount > 0


# -----------------------------------------------------------------------------
# AI Coaching Reports Management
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
    db_path: Path = DB_PATH,
) -> int:
    """Save an AI or rule-based coaching report linked to a practice session."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO coaching_reports (
                session_id, user_id, strengths, improvements, feedback,
                recommended_exercise, recommended_swara, recommended_duration,
                comparison_text, coaching_source, report_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        conn.commit()
        return cursor.lastrowid


def get_coaching_report_by_session(
    session_id: int,
    user_id: int,
    db_path: Path = DB_PATH,
) -> Optional[Dict[str, Any]]:
    """Fetch coaching report for a practice session, strictly scoped by user ID, returning structured data."""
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

        result = dict(row)

        # Parse structured report_json if present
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
                result["coaching_source"] = struct_data.get("coaching_source", result.get("coaching_source", "Carnatic Expert Rule Coach"))
                return result
            except Exception:
                pass

        # Backwards-compatibility fallback for legacy rows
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
    db_path: Path = DB_PATH,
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
        return dict(row) if row else None


# -----------------------------------------------------------------------------
# Dashboard & Progress Analytics
# -----------------------------------------------------------------------------
def get_user_dashboard_stats(user_id: int, db_path: Path = DB_PATH) -> Dict[str, Any]:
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
            (user_id,)
        )
        agg = cursor.fetchone()

        total_sessions = int(agg["total_sessions"] or 0)
        avg_acc = round(float(agg["avg_accuracy"] or 0.0), 1)
        best_acc = round(float(agg["best_accuracy"] or 0.0), 1)
        total_duration = round(float(agg["total_duration"] or 0.0), 1)

        # Calculate active daily practice streak
        cursor.execute(
            """
            SELECT DISTINCT date(timestamp) as practice_date
            FROM practice_sessions
            WHERE user_id = ?
            ORDER BY practice_date DESC
            """,
            (user_id,)
        )
        dates = [r["practice_date"] for r in cursor.fetchall()]

        streak = 0
        if dates:
            today_str = datetime.now().date().isoformat()
            yesterday_str = (datetime.now().date() - timedelta(days=1)).isoformat()

            # Streak starts if practiced today or yesterday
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

        # Format total duration nicely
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


def get_user_progress_data(user_id: int, db_path: Path = DB_PATH) -> Dict[str, Any]:
    """Retrieve structured progress data for charts and mastery insights."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()

        # Chronological session trend
        cursor.execute(
            """
            SELECT id, timestamp, target_swara, accuracy_percent, pitch_diff_cents, stability_std
            FROM practice_sessions
            WHERE user_id = ?
            ORDER BY timestamp ASC
            """,
            (user_id,)
        )
        sessions = [dict(r) for r in cursor.fetchall()]

        # Weekly aggregate
        cursor.execute(
            """
            SELECT strftime('%Y-W%W', timestamp) as week_num,
                   AVG(accuracy_percent) as avg_acc,
                   COUNT(*) as session_count
            FROM practice_sessions
            WHERE user_id = ?
            GROUP BY week_num
            ORDER BY week_num ASC
            """,
            (user_id,)
        )
        weekly = [dict(r) for r in cursor.fetchall()]

        # Monthly aggregate
        cursor.execute(
            """
            SELECT strftime('%Y-%m', timestamp) as month_name,
                   AVG(accuracy_percent) as avg_acc,
                   COUNT(*) as session_count
            FROM practice_sessions
            WHERE user_id = ?
            GROUP BY month_name
            ORDER BY month_name ASC
            """,
            (user_id,)
        )
        monthly = [dict(r) for r in cursor.fetchall()]

        # Swara-specific performance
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
            (user_id,)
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
    db_path: Path = DB_PATH,
) -> bool:
    """Persist lesson or raga-node completion for a user."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO lesson_progress (user_id, lesson_id, status, best_accuracy, completed_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, lesson_id) DO UPDATE SET
                status = excluded.status,
                best_accuracy = MAX(lesson_progress.best_accuracy, excluded.best_accuracy),
                completed_at = CURRENT_TIMESTAMP
            """,
            (user_id, lesson_id, status, float(best_accuracy)),
        )
        conn.commit()
        return True


def remove_lesson_completion(
    user_id: int,
    lesson_id: str,
    db_path: Path = DB_PATH,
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
    db_path: Path = DB_PATH,
) -> Dict[str, Dict[str, Any]]:
    """Return mapping of lesson_id -> progress details for an authenticated user."""
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT lesson_id, status, best_accuracy, completed_at FROM lesson_progress WHERE user_id = ?",
            (user_id,),
        )
        return {r["lesson_id"]: dict(r) for r in cursor.fetchall()}


def get_weekly_practice_summary(
    user_id: int,
    db_path: Path = DB_PATH,
) -> Dict[str, Any]:
    """Compute last-7-days session count, minutes, and average accuracy."""
    cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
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
            (user_id, cutoff),
        )
        row = cursor.fetchone()
        cnt = int(row["cnt"] or 0)
        avg_acc = round(float(row["avg_acc"] or 0.0), 1)
        dur_sec = float(row["dur_sec"] or 0.0)

        # Distinct days practiced in last 7 days
        cursor.execute(
            """
            SELECT COUNT(DISTINCT date(timestamp)) as active_days
            FROM practice_sessions
            WHERE user_id = ? AND timestamp >= ?
            """,
            (user_id, cutoff),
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
    db_path: Path = DB_PATH,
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


# Initialize DB on import
init_db()
