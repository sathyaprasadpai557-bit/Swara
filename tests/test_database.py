"""Unit tests for SwaraSadhana database and authentication module."""

from pathlib import Path
import tempfile
import pytest

from database import (
    authenticate_user,
    create_user,
    delete_practice_session,
    get_practice_session_audio,
    get_user_dashboard_stats,
    get_user_practice_sessions,
    get_user_progress_data,
    hash_password,
    init_db,
    reset_password,
    save_practice_session,
    update_user_preferences,
    update_user_profile,
    verify_password,
)


@pytest.fixture
def temp_db(tmp_path: Path):
    """Fixture providing an isolated temporary SQLite database."""
    db_file = tmp_path / "test_swarasadhana.db"
    init_db(db_file)
    return db_file


def test_password_hashing_and_verification():
    """Verify password hashing creates salted hashes and correctly verifies."""
    pwd = "SadhanaSecret@123"
    hashed = hash_password(pwd)
    assert hashed != pwd
    assert "$" in hashed

    # Valid password verification
    assert verify_password(pwd, hashed) is True

    # Invalid password rejection
    assert verify_password("WrongPassword", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password(pwd, "invalid$hash$format") is False


def test_user_registration_and_authentication(temp_db):
    """Verify user creation, uniqueness check, and login flow."""
    # Successful registration
    success, msg, user = create_user(
        email="student@carnatic.edu",
        password="MySecretPassword123",
        full_name="Raga Priya",
        preferred_shruti="1 Kattai (C)",
        db_path=temp_db,
    )
    assert success is True
    assert user is not None
    assert user["email"] == "student@carnatic.edu"
    assert user["full_name"] == "Raga Priya"

    # Duplicate registration rejection
    dup_success, dup_msg, _ = create_user(
        email="student@carnatic.edu",
        password="AnotherPassword",
        full_name="Duplicate User",
        db_path=temp_db,
    )
    assert dup_success is False
    assert "already exists" in dup_msg

    # Successful authentication
    auth_success, auth_msg, auth_user = authenticate_user(
        email="student@carnatic.edu",
        password="MySecretPassword123",
        db_path=temp_db,
    )
    assert auth_success is True
    assert auth_user["id"] == user["id"]

    # Failed authentication with wrong password
    fail_auth, _, _ = authenticate_user(
        email="student@carnatic.edu",
        password="WrongPassword!",
        db_path=temp_db,
    )
    assert fail_auth is False


def test_password_reset(temp_db):
    """Verify password reset workflow."""
    create_user("user1@example.com", "OldPassword123", "User One", db_path=temp_db)

    # Reset password
    success, msg = reset_password("user1@example.com", "NewPassword456", db_path=temp_db)
    assert success is True

    # Authenticate with new password
    auth_ok, _, user = authenticate_user("user1@example.com", "NewPassword456", db_path=temp_db)
    assert auth_ok is True

    # Old password no longer works
    old_ok, _, _ = authenticate_user("user1@example.com", "OldPassword123", db_path=temp_db)
    assert old_ok is False


def test_practice_session_persistence_and_user_isolation(temp_db):
    """Verify practice sessions save correctly and users cannot access other users' data."""
    # Create two distinct users
    _, _, user1 = create_user("singer1@example.com", "Pass1234", "Singer One", db_path=temp_db)
    _, _, user2 = create_user("singer2@example.com", "Pass1234", "Singer Two", db_path=temp_db)

    # Save session for User 1
    session_id_1 = save_practice_session(
        user_id=user1["id"],
        target_swara="Sa",
        swara_variant="Shadjam (S)",
        shruti="1 Kattai (C)",
        target_hz=261.63,
        detected_hz=262.10,
        accuracy_percent=94.5,
        pitch_diff_cents=3.1,
        stability_std=4.2,
        duration_sec=3.5,
        result_label="Excellent",
        feedback_message="Accurate intonation!",
        audio_bytes=b"RIFF_FAKE_WAV_USER_1",
        db_path=temp_db,
    )
    assert session_id_1 > 0

    # Save session for User 2
    save_practice_session(
        user_id=user2["id"],
        target_swara="Pa",
        swara_variant="Panchamam (P)",
        shruti="1 Kattai (C)",
        target_hz=392.45,
        detected_hz=390.10,
        accuracy_percent=88.0,
        pitch_diff_cents=-10.2,
        stability_std=5.1,
        duration_sec=4.0,
        result_label="Good",
        feedback_message="Good intonation.",
        audio_bytes=b"RIFF_FAKE_WAV_USER_2",
        db_path=temp_db,
    )

    # User 1 history should only see User 1's session
    sessions_user1 = get_user_practice_sessions(user1["id"], db_path=temp_db)
    assert len(sessions_user1) == 1
    assert sessions_user1[0]["target_swara"] == "Sa"
    assert sessions_user1[0]["user_id"] == user1["id"]

    # User 2 history should only see User 2's session
    sessions_user2 = get_user_practice_sessions(user2["id"], db_path=temp_db)
    assert len(sessions_user2) == 1
    assert sessions_user2[0]["target_swara"] == "Pa"
    assert sessions_user2[0]["user_id"] == user2["id"]

    # User 1 can fetch their audio
    audio = get_practice_session_audio(session_id_1, user1["id"], db_path=temp_db)
    assert audio == b"RIFF_FAKE_WAV_USER_1"

    # User 2 CANNOT fetch User 1's audio (cross-tenant security check)
    forbidden_audio = get_practice_session_audio(session_id_1, user2["id"], db_path=temp_db)
    assert forbidden_audio is None

    # User 2 CANNOT delete User 1's session
    del_forbidden = delete_practice_session(session_id_1, user2["id"], db_path=temp_db)
    assert del_forbidden is False
    assert len(get_user_practice_sessions(user1["id"], db_path=temp_db)) == 1

    # User 1 CAN delete their own session
    del_ok = delete_practice_session(session_id_1, user1["id"], db_path=temp_db)
    assert del_ok is True
    assert len(get_user_practice_sessions(user1["id"], db_path=temp_db)) == 0


def test_dashboard_stats_and_progress_analytics(temp_db):
    """Verify aggregated dashboard statistics and progress analytics."""
    _, _, user = create_user("analyst@example.com", "Pass1234", "Analyst", db_path=temp_db)

    # Empty stats for new user
    stats0 = get_user_dashboard_stats(user["id"], db_path=temp_db)
    assert stats0["total_sessions"] == 0
    assert stats0["avg_accuracy"] == 0.0

    progress0 = get_user_progress_data(user["id"], db_path=temp_db)
    assert len(progress0["sessions"]) == 0

    # Add 2 sessions
    save_practice_session(
        user_id=user["id"],
        target_swara="Sa",
        swara_variant="Shadjam",
        shruti="1 Kattai (C)",
        target_hz=261.63,
        detected_hz=261.63,
        accuracy_percent=96.0,
        pitch_diff_cents=0.0,
        stability_std=2.0,
        duration_sec=3.0,
        result_label="Excellent",
        db_path=temp_db,
    )
    save_practice_session(
        user_id=user["id"],
        target_swara="Sa",
        swara_variant="Shadjam",
        shruti="1 Kattai (C)",
        target_hz=261.63,
        detected_hz=263.0,
        accuracy_percent=90.0,
        pitch_diff_cents=9.0,
        stability_std=4.0,
        duration_sec=4.0,
        result_label="Good",
        db_path=temp_db,
    )

    stats = get_user_dashboard_stats(user["id"], db_path=temp_db)
    assert stats["total_sessions"] == 2
    assert stats["avg_accuracy"] == 93.0
    assert stats["best_accuracy"] == 96.0
    assert stats["total_duration_sec"] == 7.0

    progress = get_user_progress_data(user["id"], db_path=temp_db)
    assert len(progress["sessions"]) == 2
    assert len(progress["swaras_mastered"]) == 1
    assert progress["swaras_mastered"][0]["swara"] == "Sa"
