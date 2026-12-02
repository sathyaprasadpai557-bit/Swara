"""Flask Cloud Synchronization & Authentication API for SwaraSadhana.

Shares the same SQLite schema and PBKDF2 authentication utilities in database.py
without disrupting the existing Streamlit web application.
"""

import base64
from datetime import timedelta
import os
from pathlib import Path
import secrets
from typing import Any, Dict, List, Optional, Union

from flask import Flask, Response, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    get_jwt_identity,
    jwt_required,
)
from werkzeug.exceptions import HTTPException

import database
from reference_mapping import normalize_shruti_label


def _load_optional_env(env_file: Path) -> None:
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def _resolve_db_path(explicit_db_path: Optional[Union[Path, str]] = None) -> Union[Path, str]:
    if explicit_db_path is not None:
        return explicit_db_path if database._is_pg_dsn(explicit_db_path) else Path(explicit_db_path)
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if database._is_pg_dsn(db_url):
        return db_url
    env_path = os.environ.get("SWARASADHANA_DB_PATH")
    if env_path:
        return Path(env_path)
    return database.DB_PATH


def _serialize_session_row(row_dict: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": int(row_dict["id"]),
        "client_sync_id": row_dict.get("client_sync_id") or f"srv_{row_dict['id']}",
        "timestamp": str(database._format_db_value(row_dict.get("timestamp", ""))),
        "target_swara": row_dict.get("target_swara", "Sa"),
        "swara_variant": row_dict.get("swara_variant") or "",
        "shruti": normalize_shruti_label(row_dict.get("shruti", "1 Kattai (C)")),
        "target_hz": row_dict.get("target_hz"),
        "detected_hz": float(row_dict.get("detected_hz") or 0.0),
        "accuracy_percent": float(row_dict.get("accuracy_percent") or 0.0),
        "pitch_diff_cents": float(row_dict.get("pitch_diff_cents") or 0.0),
        "stability_std": float(row_dict.get("stability_std") or 0.0),
        "duration_sec": float(row_dict.get("duration_sec") or 0.0),
        "result_label": row_dict.get("result_label", "Good"),
        "feedback_message": row_dict.get("feedback_message") or "",
        "has_audio": bool(row_dict.get("has_audio", False)),
    }


def _fetch_sessions_with_sync_id(
    user_id: int, db_path: Union[Path, str], limit: Optional[int] = None
) -> List[Dict[str, Any]]:
    with database.get_connection(db_path) as conn:
        query = """
            SELECT id, user_id, timestamp, target_swara, swara_variant, shruti,
                   target_hz, detected_hz, accuracy_percent, pitch_diff_cents,
                   stability_std, duration_sec, result_label, feedback_message,
                   client_sync_id, (audio_blob IS NOT NULL) AS has_audio
            FROM practice_sessions
            WHERE user_id = ?
            ORDER BY timestamp DESC, id DESC
        """
        params: List[Any] = [user_id]
        if limit and limit > 0:
            query += " LIMIT ?"
            params.append(limit)
        rows = conn.execute(query, params).fetchall()
        return [_serialize_session_row(dict(r)) for r in rows]


def create_app(db_path: Optional[Union[Path, str]] = None) -> Flask:
    """Create and configure the production-ready Flask API server."""
    backend_dir = Path(__file__).resolve().parent
    _load_optional_env(backend_dir / ".env")
    _load_optional_env(backend_dir.parent / ".env")

    app = Flask(__name__)

    resolved_db = _resolve_db_path(db_path)
    database.init_db(resolved_db)
    # Release any pre-fork pool threads so Gunicorn workers create fresh pools cleanly
    database.close_pg_pools()

    jwt_secret = os.environ.get("JWT_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if not jwt_secret:
        # Stable process-local fallback for local/dev testing; production sets JWT_SECRET_KEY env var.
        jwt_secret = secrets.token_hex(32)

    app.config["SWARASADHANA_DB_PATH"] = resolved_db
    app.config["JWT_SECRET_KEY"] = jwt_secret
    app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(days=30)

    cors_raw = os.environ.get("CORS_ORIGINS", "*")
    origins = "*" if cors_raw.strip() == "*" else [o.strip() for o in cors_raw.split(",") if o.strip()]
    CORS(app, resources={r"/api/*": {"origins": origins}})
    JWTManager(app)

    def current_db() -> Union[Path, str]:
        return app.config["SWARASADHANA_DB_PATH"]

    def sanitize_user(user_dict: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "id": int(user_dict["id"]),
            "email": user_dict["email"],
            "full_name": user_dict["full_name"],
            "preferred_shruti": normalize_shruti_label(user_dict.get("preferred_shruti")),
            "avatar_icon": user_dict.get("avatar_icon", "🎵"),
        }

    @app.get("/")
    def root_status():
        return jsonify({
            "status": "ok",
            "service": "swarasadhana-api",
            "health": "/api/health",
        }), 200

    @app.get("/api/health")
    def health():
        db_target = current_db()
        is_pg, _, _ = database.resolve_database_target(db_target)
        engine = "postgresql" if is_pg else "sqlite"
        try:
            with database.get_connection(db_target) as conn:
                conn.execute("SELECT 1").fetchone()
            return jsonify({"status": "ok", "service": "swarasadhana-api", "database": engine}), 200
        except Exception as exc:
            return jsonify({
                "status": "error",
                "service": "swarasadhana-api",
                "database": engine,
                "error": str(exc),
            }), 503

    @app.post("/api/auth/register")
    def register():
        payload = request.get_json(silent=True) or {}
        email = str(payload.get("email") or "").strip()
        password = str(payload.get("password") or "")
        full_name = str(payload.get("full_name") or "").strip()
        preferred_shruti = normalize_shruti_label(payload.get("preferred_shruti") or "1 Kattai (C)")

        ok, msg, user = database.create_user(
            email=email,
            password=password,
            full_name=full_name,
            preferred_shruti=preferred_shruti,
            db_path=current_db(),
        )
        if not ok or user is None:
            return jsonify({"error": msg}), 400

        token = create_access_token(identity=str(user["id"]))
        prefs = database.get_user_preferences(user["id"], db_path=current_db())
        return jsonify({
            "access_token": token,
            "user": sanitize_user(user),
            "preferences": prefs,
        }), 201

    @app.post("/api/auth/login")
    def login():
        payload = request.get_json(silent=True) or {}
        email = str(payload.get("email") or "").strip()
        password = str(payload.get("password") or "")

        ok, msg, user = database.authenticate_user(email=email, password=password, db_path=current_db())
        if not ok or user is None:
            return jsonify({"error": msg}), 401

        token = create_access_token(identity=str(user["id"]))
        db = current_db()
        return jsonify({
            "access_token": token,
            "user": sanitize_user(user),
            "preferences": database.get_user_preferences(user["id"], db_path=db),
            "stats": database.get_user_dashboard_stats(user["id"], db_path=db),
            "sessions": _fetch_sessions_with_sync_id(user["id"], db_path=db),
        }), 200

    @app.post("/api/auth/reset-password")
    def reset_password():
        payload = request.get_json(silent=True) or {}
        email = str(payload.get("email") or "").strip()
        new_password = str(payload.get("new_password") or "")
        ok, msg = database.reset_user_password(email=email, new_password=new_password, db_path=current_db())
        if not ok:
            return jsonify({"error": msg}), 400
        return jsonify({"message": msg}), 200

    @app.get("/api/user/me")
    @jwt_required()
    def get_me():
        user_id = int(get_jwt_identity())
        db = current_db()
        user = database.get_user_by_id(user_id, db_path=db)
        if not user:
            return jsonify({"error": "User not found"}), 404
        return jsonify({
            "user": sanitize_user(user),
            "preferences": database.get_user_preferences(user_id, db_path=db),
            "stats": database.get_user_dashboard_stats(user_id, db_path=db),
        }), 200

    @app.route("/api/user/preferences", methods=["PUT", "POST"])
    @jwt_required()
    def update_preferences():
        user_id = int(get_jwt_identity())
        payload = request.get_json(silent=True) or {}
        db = current_db()
        user = database.get_user_by_id(user_id, db_path=db)
        if not user:
            return jsonify({"error": "User not found"}), 404

        preferred_shruti = normalize_shruti_label(payload.get("preferred_shruti") or user.get("preferred_shruti"))
        full_name = str(payload.get("full_name") or user.get("full_name") or "").strip()
        avatar_icon = str(payload.get("avatar_icon") or user.get("avatar_icon") or "🎵")

        database.update_user_profile(
            user_id=user_id,
            full_name=full_name,
            preferred_shruti=preferred_shruti,
            avatar_icon=avatar_icon,
            db_path=db,
        )

        curr_prefs = database.get_user_preferences(user_id, db_path=db)
        count_in = bool(payload.get("count_in_enabled", curr_prefs.get("count_in_enabled", True)))
        count_in_sound = bool(payload.get("count_in_sound_enabled", curr_prefs.get("count_in_sound_enabled", True)))
        database.update_user_preferences(
            user_id=user_id,
            count_in_enabled=count_in,
            count_in_sound_enabled=count_in_sound,
            default_octave="Madhya Sthayi (Middle Octave)",
            db_path=db,
        )

        updated_user = database.get_user_by_id(user_id, db_path=db)
        return jsonify({
            "user": sanitize_user(updated_user),
            "preferences": database.get_user_preferences(user_id, db_path=db),
        }), 200

    @app.get("/api/sessions")
    @jwt_required()
    def list_sessions():
        user_id = int(get_jwt_identity())
        db = current_db()
        return jsonify({
            "sessions": _fetch_sessions_with_sync_id(user_id, db_path=db),
            "stats": database.get_user_dashboard_stats(user_id, db_path=db),
            "weekly": database.get_weekly_practice_summary(user_id, db_path=db),
            "progress": database.get_user_progress_data(user_id, db_path=db),
        }), 200

    @app.post("/api/sessions/sync")
    @jwt_required()
    def sync_sessions():
        user_id = int(get_jwt_identity())
        payload = request.get_json(silent=True) or {}
        incoming = payload.get("sessions", [])
        if not isinstance(incoming, list):
            return jsonify({"error": "'sessions' must be a JSON array"}), 400

        db = current_db()
        synced_ids: List[str] = []
        inserted_count = 0

        for item in incoming:
            if not isinstance(item, dict):
                continue
            sync_id = str(item.get("client_sync_id") or "").strip()
            if not sync_id:
                continue

            audio_bytes: Optional[bytes] = None
            audio_b64 = item.get("audio_base64")
            if isinstance(audio_b64, str) and audio_b64:
                try:
                    audio_bytes = base64.b64decode(audio_b64)
                except Exception:
                    audio_bytes = None

            _, inserted = database.save_or_sync_practice_session(
                user_id=user_id,
                target_swara=str(item.get("target_swara") or "Sa"),
                swara_variant=str(item.get("swara_variant") or ""),
                shruti=normalize_shruti_label(item.get("shruti") or "1 Kattai (C)"),
                target_hz=float(item["target_hz"]) if item.get("target_hz") is not None else None,
                detected_hz=float(item.get("detected_hz") or 0.0),
                accuracy_percent=float(item.get("accuracy_percent") or 0.0),
                pitch_diff_cents=float(item.get("pitch_diff_cents") or 0.0),
                stability_std=float(item.get("stability_std") or 0.0),
                duration_sec=float(item.get("duration_sec") or 0.0),
                result_label=str(item.get("result_label") or "Good"),
                feedback_message=str(item.get("feedback_message") or ""),
                audio_bytes=audio_bytes,
                client_sync_id=sync_id,
                timestamp=str(item.get("timestamp") or "") or None,
                db_path=db,
            )
            synced_ids.append(sync_id)
            if inserted:
                inserted_count += 1

        return jsonify({
            "synced_ids": synced_ids,
            "inserted_count": inserted_count,
            "sessions": _fetch_sessions_with_sync_id(user_id, db_path=db),
            "stats": database.get_user_dashboard_stats(user_id, db_path=db),
            "weekly": database.get_weekly_practice_summary(user_id, db_path=db),
            "progress": database.get_user_progress_data(user_id, db_path=db),
        }), 200

    @app.get("/api/sessions/<int:session_id>/audio")
    @jwt_required()
    def get_session_audio(session_id: int):
        user_id = int(get_jwt_identity())
        audio_bytes = database.get_practice_session_audio(session_id=session_id, user_id=user_id, db_path=current_db())
        if not audio_bytes:
            return jsonify({"error": "Audio not found"}), 404
        return Response(audio_bytes, mimetype="audio/wav")

    @app.delete("/api/sessions/<int:session_id>")
    @jwt_required()
    def remove_session(session_id: int):
        user_id = int(get_jwt_identity())
        deleted = database.delete_practice_session(session_id=session_id, user_id=user_id, db_path=current_db())
        if not deleted:
            return jsonify({"error": "Session not found"}), 404
        return jsonify({"deleted": True, "id": session_id}), 200

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        if isinstance(exc, HTTPException):
            return exc
        return jsonify({"error": f"Internal server error: {str(exc)}"}), 500

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
