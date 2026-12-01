"""End-to-End integration tests for SwaraSadhana platform."""

from pathlib import Path
import numpy as np
import pytest

from database import (
    authenticate_user,
    create_user,
    delete_practice_session,
    get_user_dashboard_stats,
    get_user_practice_sessions,
    get_user_progress_data,
    init_db,
    save_practice_session,
    update_user_preferences,
    update_user_profile,
)
from evaluation import evaluate_swara_attempt
from input_validation import validate_practice_attempt
from pitch_estimation import PitchTrackingResult, estimate_pitch_pyin
from reference_mapping import calculate_target_frequency


@pytest.fixture
def clean_db(tmp_path: Path):
    """Provide clean temporary database for end-to-end flow testing."""
    db_file = tmp_path / "e2e_swarasadhana.db"
    init_db(db_file)
    return db_file


def test_full_user_journey_practice_to_dashboard(clean_db):
    """Test full journey: Signup -> Practice take -> Session Persistence -> Dashboard & Progress update."""
    # 1. Signup
    ok, msg, user = create_user(
        email="sadhaka@music.org",
        password="CarnaticPassword123",
        full_name="Carnatic Sadhaka",
        preferred_shruti="1 Kattai (C)",
        db_path=clean_db,
    )
    assert ok is True
    user_id = user["id"]

    # 2. Verify initial empty dashboard
    stats0 = get_user_dashboard_stats(user_id, db_path=clean_db)
    assert stats0["total_sessions"] == 0
    assert stats0["avg_accuracy"] == 0.0

    # 3. Simulate a successful practice session on Sa (261.63 Hz)
    target_hz = calculate_target_frequency(261.63, 1.0, 0)
    sr = 22050
    t = np.linspace(0, 2.0, int(sr * 2.0), endpoint=False)
    audio_mono = 0.8 * np.sin(2 * np.pi * 261.63 * t)

    tracking_res = estimate_pitch_pyin(audio_mono, sr)

    val_report = validate_practice_attempt(
        audio_mono=audio_mono,
        sample_rate=sr,
        voiced_mask=tracking_res.voiced_mask,
        f0_hz=tracking_res.f0_hz,
        hop_length=tracking_res.hop_length,
    )
    assert val_report.is_valid_attempt is True

    eval_report = evaluate_swara_attempt(
        tracking_result=tracking_res,
        validation_report=val_report,
        target_hz=target_hz,
        tonic_hz=261.63,
        target_swara_label="Sa (Shadjam)",
        full_penalty_cents=100.0,
    )
    assert eval_report.is_valid_attempt is True
    assert eval_report.pitch_accuracy_percent is not None
    assert eval_report.pitch_accuracy_percent >= 90.0

    # 4. Save session to database
    sess_id = save_practice_session(
        user_id=user_id,
        target_swara="Sa",
        swara_variant="Shadjam (S)",
        shruti="1 Kattai (C)",
        target_hz=target_hz,
        detected_hz=eval_report.representative_hz,
        accuracy_percent=eval_report.pitch_accuracy_percent,
        pitch_diff_cents=eval_report.pitch_difference_cents,
        stability_std=eval_report.cents_stability_std,
        duration_sec=eval_report.voiced_duration_seconds,
        result_label=eval_report.simple_result,
        feedback_message=eval_report.feedback_message,
        audio_bytes=b"WAV_BYTES_DATA",
        db_path=clean_db,
    )
    assert sess_id > 0

    # 5. Verify Dashboard stats updated
    stats1 = get_user_dashboard_stats(user_id, db_path=clean_db)
    assert stats1["total_sessions"] == 1
    assert stats1["avg_accuracy"] == eval_report.pitch_accuracy_percent
    assert stats1["best_accuracy"] == eval_report.pitch_accuracy_percent
    assert stats1["current_streak_days"] == 1

    # 6. Verify History contains the session
    history = get_user_practice_sessions(user_id, db_path=clean_db)
    assert len(history) == 1
    assert history[0]["target_swara"] == "Sa"
    assert history[0]["accuracy_percent"] == eval_report.pitch_accuracy_percent

    # 7. Verify Progress shows the session trend
    progress = get_user_progress_data(user_id, db_path=clean_db)
    assert len(progress["sessions"]) == 1
    assert progress["sessions"][0]["accuracy_percent"] == eval_report.pitch_accuracy_percent


def test_user_preferences_and_profile_updates(clean_db):
    """Test updating user profile details and practice preferences."""
    _, _, user = create_user("student2@music.org", "Pass1234", "Initial Name", db_path=clean_db)
    user_id = user["id"]

    # Update profile
    prof_ok = update_user_profile(
        user_id=user_id,
        full_name="Master Singer",
        preferred_shruti="2 Kattai (D)",
        avatar_icon="🪕",
        db_path=clean_db,
    )
    assert prof_ok is True

    # Update preferences
    pref_ok = update_user_preferences(
        user_id=user_id,
        count_in_enabled=False,
        count_in_sound_enabled=False,
        default_octave="Tara Sthayi (Higher Octave)",
        db_path=clean_db,
    )
    assert pref_ok is True
