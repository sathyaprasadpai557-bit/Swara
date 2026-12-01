"""Tests for SwaraSadhana Complete UI/UX Studio Transformation modules."""

import base64
import io
from pathlib import Path
import wave

import numpy as np
import pytest

from curriculum_data import (
    LESSONS_CATALOG,
    RAGA_JOURNEY_PATH,
    RAGAS_CATALOG,
    RESOURCES_CATALOG,
    synthesize_swara_sequence_wav,
)
from database import (
    create_user,
    get_user_lesson_progress,
    get_user_milestones,
    get_weekly_practice_summary,
    init_db,
    mark_lesson_status,
    remove_lesson_completion,
    save_practice_session,
)
from theme import GLOBAL_STUDIO_CSS, PALETTE, get_veena_logo_b64, render_brand_lockup
from visualization import create_waveform_figure


def test_theme_palette_brand_and_mobile_css():
    """Verify dark purple/gold palette, independent Veena logo, and mobile nav selectors."""
    assert PALETTE["bg_primary"] == "#100B20"
    assert PALETTE["bg_secondary"] == "#19132D"
    assert PALETTE["card"] == "#241A3B"
    assert PALETTE["gold"] == "#E9B44C"
    assert PALETTE["violet"] == "#A66CFF"
    assert PALETTE["amber"] == "#FFB547"
    assert PALETTE["ivory"] == "#F7F1E8"
    assert PALETTE["lavender"] == "#B8AECF"

    logo_b64 = get_veena_logo_b64()
    svg_text = base64.b64decode(logo_b64).decode("utf-8")
    assert "<svg" in svg_text
    assert 'viewBox="0 0 100 100"' in svg_text

    lockup_html = render_brand_lockup()
    assert "Swara" in lockup_html and "Sadhana" in lockup_html
    assert "स्वर साधना" in lockup_html

    assert ".st-key-mobile_bottom_nav" in GLOBAL_STUDIO_CSS
    assert ".st-key-mobile_more_nav" in GLOBAL_STUDIO_CSS


def test_curriculum_catalog_and_wav_synthesis():
    """Verify authentic Carnatic curriculum catalogs and Just-Intonation WAV audio output."""
    assert len(RAGAS_CATALOG) >= 6
    assert len(LESSONS_CATALOG) >= 6
    assert len(RAGA_JOURNEY_PATH) >= 3
    assert len(RESOURCES_CATALOG) >= 4

    wav_bytes = synthesize_swara_sequence_wav(["Sa", "Ri2", "Ga3", "Pa"], tonic_hz=261.63, note_duration=0.2)
    assert wav_bytes[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 22050
        assert wf.getnframes() > 8000


def test_database_lesson_progress_weekly_summary_and_milestones(tmp_path: Path):
    """Verify non-breaking lesson progress persistence, weekly insights, and dynamic milestones."""
    db_file = tmp_path / "studio_transform.db"
    init_db(db_file)

    ok, _, user = create_user(
        email="studio_user@example.com",
        password="ValidPassword123",
        full_name="Studio Tester",
        preferred_shruti="1 Kattai (C)",
        db_path=db_file,
    )
    assert ok is True
    uid = user["id"]

    # Initially zero sessions and no completed lessons
    assert get_user_lesson_progress(uid, db_path=db_file) == {}
    weekly0 = get_weekly_practice_summary(uid, db_path=db_file)
    assert weekly0["sessions_this_week"] == 0

    # Mark lesson completed and check MAX(best_accuracy)
    assert mark_lesson_status(uid, "sarali_1", status="completed", best_accuracy=88.5, db_path=db_file) is True
    assert mark_lesson_status(uid, "sarali_1", status="completed", best_accuracy=82.0, db_path=db_file) is True
    prog = get_user_lesson_progress(uid, db_path=db_file)
    assert prog["sarali_1"]["status"] == "completed"
    assert prog["sarali_1"]["best_accuracy"] == pytest.approx(88.5)

    # Add real practice session and check weekly + milestone unlock
    save_practice_session(
        user_id=uid,
        target_swara="Sa",
        swara_variant="Shadjam (S)",
        shruti="1 Kattai (C)",
        target_hz=261.63,
        detected_hz=261.8,
        accuracy_percent=94.2,
        pitch_diff_cents=1.1,
        stability_std=4.5,
        duration_sec=5.0,
        result_label="Excellent",
        feedback_message="Steady Shadjam.",
        audio_bytes=b"FAKE_WAV",
        db_path=db_file,
    )

    weekly1 = get_weekly_practice_summary(uid, db_path=db_file)
    assert weekly1["sessions_this_week"] == 1
    assert weekly1["weekly_avg_accuracy"] == pytest.approx(94.2)

    milestones = {m["id"]: m for m in get_user_milestones(uid, db_path=db_file)}
    assert milestones["first_swara"]["unlocked"] is True
    assert milestones["steady_pitch"]["unlocked"] is True

    # Toggle removal works cleanly
    assert remove_lesson_completion(uid, "sarali_1", db_path=db_file) is True
    assert "sarali_1" not in get_user_lesson_progress(uid, db_path=db_file)


def test_waveform_figure_and_complete_ai_coach_removal():
    """Verify dark waveform visualization and complete removal of AI Swara Coach feature."""
    sr = 8000
    t = np.linspace(0, 0.5, int(sr * 0.5), endpoint=False)
    wave_fig = create_waveform_figure(0.6 * np.sin(2 * np.pi * 261.63 * t), sr)
    assert wave_fig is not None
    assert wave_fig.layout.paper_bgcolor == "#100B20"
    assert wave_fig.data[0].line.color == "#A66CFF"

    assert not Path("ai_coach.py").exists()
    assert not Path("analysis_ui.py").exists()

    for py_name in ("app.py", "dashboard_ui.py", "history_ui.py", "progress_ui.py", "auth_ui.py"):
        src = Path(py_name).read_text(encoding="utf-8")
        for forbidden in (
            "ai_coach",
            "generate_ai_coaching",
            "AI Swara Coach",
            "Your Mistake",
            "How to Improve",
            "Next Practice",
            "generativelanguage",
        ):
            assert forbidden not in src, f"{forbidden} unexpectedly found in {py_name}"


def test_auth_ui_uses_rectangular_buttons_and_simplified_studio_routes():
    """Verify sharp-only shrutis, 4-item main navigation, and removal of requested practice/dashboard sections."""
    from reference_mapping import CARNATIC_KATTAI_MAP, normalize_shruti_label

    expected_shrutis = [
        "1 Kattai (C)",
        "1.5 Kattai (C#)",
        "2 Kattai (D)",
        "2.5 Kattai (D#)",
        "3 Kattai (E)",
        "4 Kattai (F)",
        "4.5 Kattai (F#)",
        "5 Kattai (G)",
        "5.5 Kattai (G#)",
        "6 Kattai (A)",
        "6.5 Kattai (A#)",
        "7 Kattai (B)",
    ]
    assert list(CARNATIC_KATTAI_MAP.keys()) == expected_shrutis
    for flat_token in ("Db", "Eb", "Gb", "Ab", "Bb"):
        assert all(flat_token not in k for k in CARNATIC_KATTAI_MAP)

    assert normalize_shruti_label("1.5 Kattai (C# / Db)") == "1.5 Kattai (C#)"
    assert normalize_shruti_label("6.5 Kattai (A# / Bb)") == "6.5 Kattai (A#)"

    auth_src = Path("auth_ui.py").read_text(encoding="utf-8")
    assert "st.radio(" not in auth_src
    assert 'key="auth_toggle_buttons"' in auth_src

    app_src = Path("app.py").read_text(encoding="utf-8")
    for route in ["dashboard", "practice", "history", "progress"]:
        assert f'current_page == "{route}"' in app_src

    for removed in ["Raga Focus", "Practice Exercise", "Select Octave / Sthayi", "Live AI Swara Coach"]:
        assert removed not in app_src

    dash_src = Path("dashboard_ui.py").read_text(encoding="utf-8")
    assert "Accuracy Trends" in dash_src
    assert "AI Swara Coach" not in dash_src

    profile_src = Path("profile_ui.py").read_text(encoding="utf-8")
    assert "Default Octave / Sthayi" not in profile_src
