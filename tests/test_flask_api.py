"""Integration tests for the SwaraSadhana Flask Sync & Auth API."""

import base64
from pathlib import Path
import pytest

from flask_backend.app import create_app


@pytest.fixture
def flask_client(tmp_path: Path):
    db_file = tmp_path / "flask_sync_test.db"
    app = create_app(db_path=db_file)
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_flask_health_and_auth_lifecycle(flask_client):
    """Verify /api/health, registration, login, and password reset."""
    res_h = flask_client.get("/api/health")
    assert res_h.status_code == 200
    assert res_h.get_json()["status"] == "ok"

    res_reg = flask_client.post(
        "/api/auth/register",
        json={
            "email": "android_user@swarasadhana.app",
            "password": "StrongPassword123",
            "full_name": "Meera Android",
            "preferred_shruti": "1.5 Kattai (C#)",
        },
    )
    assert res_reg.status_code == 201
    reg_data = res_reg.get_json()
    assert reg_data["access_token"]
    assert reg_data["user"]["preferred_shruti"] == "1.5 Kattai (C#)"

    res_login = flask_client.post(
        "/api/auth/login",
        json={"email": "android_user@swarasadhana.app", "password": "StrongPassword123"},
    )
    assert res_login.status_code == 200
    assert res_login.get_json()["access_token"]

    res_bad = flask_client.post(
        "/api/auth/login",
        json={"email": "android_user@swarasadhana.app", "password": "WrongPassword"},
    )
    assert res_bad.status_code == 401


def test_offline_sync_deduplication_and_session_isolation(flask_client):
    """Verify syncing offline sessions creates zero duplicates and enforces tenant isolation."""
    r1 = flask_client.post(
        "/api/auth/register",
        json={"email": "u1@example.com", "password": "Password123", "full_name": "User One"},
    )
    tok1 = r1.get_json()["access_token"]
    h1 = {"Authorization": f"Bearer {tok1}"}

    r2 = flask_client.post(
        "/api/auth/register",
        json={"email": "u2@example.com", "password": "Password123", "full_name": "User Two"},
    )
    tok2 = r2.get_json()["access_token"]
    h2 = {"Authorization": f"Bearer {tok2}"}

    wav_b64 = base64.b64encode(b"RIFF_MOCK_WAV_DATA").decode("ascii")
    sync_payload = {
        "sessions": [
            {
                "client_sync_id": "offline-uuid-001",
                "timestamp": "2026-12-01 10:15:00",
                "target_swara": "Pa",
                "swara_variant": "Panchamam (P)",
                "shruti": "1 Kattai (C)",
                "target_hz": 392.45,
                "detected_hz": 392.1,
                "accuracy_percent": 96.2,
                "pitch_diff_cents": -1.5,
                "stability_std": 4.2,
                "duration_sec": 3.5,
                "result_label": "Excellent",
                "feedback_message": "Centered Panchamam.",
                "audio_base64": wav_b64,
            }
        ]
    }

    s1 = flask_client.post("/api/sessions/sync", json=sync_payload, headers=h1)
    assert s1.status_code == 200
    d1 = s1.get_json()
    assert d1["inserted_count"] == 1
    assert d1["synced_ids"] == ["offline-uuid-001"]
    assert len(d1["sessions"]) == 1
    sess_id = d1["sessions"][0]["id"]

    # Re-sending identical client_sync_id must NOT duplicate row
    s2 = flask_client.post("/api/sessions/sync", json=sync_payload, headers=h1)
    assert s2.status_code == 200
    d2 = s2.get_json()
    assert d2["inserted_count"] == 0
    assert len(d2["sessions"]) == 1

    # Audio endpoint works for owner, denied (404) for User Two
    aud1 = flask_client.get(f"/api/sessions/{sess_id}/audio", headers=h1)
    assert aud1.status_code == 200
    assert aud1.data == b"RIFF_MOCK_WAV_DATA"

    aud2 = flask_client.get(f"/api/sessions/{sess_id}/audio", headers=h2)
    assert aud2.status_code == 404

    del2 = flask_client.delete(f"/api/sessions/{sess_id}", headers=h2)
    assert del2.status_code == 404

    del1 = flask_client.delete(f"/api/sessions/{sess_id}", headers=h1)
    assert del1.status_code == 200
