"""Render tests for Login, Home, Practice, History, and Progress pages without AI Swara Coach."""

from pathlib import Path
from unittest.mock import MagicMock, patch
import uuid

from database import create_user, get_connection, save_practice_session


def _make_st_mock(page_key: str, user: dict):
    mock_st = MagicMock()
    mock_st.session_state = {
        "user": user,
        "current_page": page_key,
        "last_target_key": None,
        "last_audio_hash": None,
        "current_report": None,
        "current_audio_metadata": None,
        "current_audio_bytes": None,
        "show_accuracy_popup": False,
        "preview_trigger_id": 0,
        "last_saved_session_hash": None,
        "practice_target_swara": "Sa",
    }

    def _cols(spec, **kwargs):
        n = spec if isinstance(spec, int) else len(spec)
        cols = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__ = MagicMock(return_value=c)
            c.__exit__ = MagicMock(return_value=False)
            cols.append(c)
        return cols

    mock_st.columns.side_effect = _cols
    mock_st.button.return_value = False
    mock_st.checkbox.return_value = True
    mock_st.text_input.return_value = ""
    mock_st.file_uploader.return_value = None
    mock_st.selectbox.side_effect = lambda label, options=(), index=0, **kwargs: (
        options[index] if options and 0 <= index < len(options) else (options[0] if options else "")
    )
    ctx = MagicMock()
    ctx.__enter__ = MagicMock(return_value=ctx)
    ctx.__exit__ = MagicMock(return_value=False)
    mock_st.container.return_value = ctx
    return mock_st


def test_all_pages_render_without_ai_coach():
    """Render Login, Home, Practice, History, and Progress pages and assert no AI Coach content appears."""
    import app
    import auth_ui
    import dashboard_ui
    import history_ui
    import progress_ui

    email = f"pagetest_{uuid.uuid4().hex[:8]}@example.com"
    ok, _, user = create_user(
        email=email,
        password="ValidPassword123",
        full_name="Page Test Vocalist",
        preferred_shruti="1 Kattai (C)",
    )
    assert ok and user is not None

    try:
        save_practice_session(
            user_id=user["id"],
            target_swara="Sa",
            swara_variant="Shadjam (S)",
            shruti="1 Kattai (C)",
            target_hz=261.63,
            detected_hz=261.9,
            accuracy_percent=95.0,
            pitch_diff_cents=1.8,
            stability_std=5.0,
            duration_sec=4.0,
            result_label="Excellent",
            feedback_message="Steady Shadjam.",
            audio_bytes=b"FAKE_WAV",
        )

        # 1. Login page
        st_login = _make_st_mock("login", None)
        with patch.object(auth_ui, "st", st_login):
            auth_ui.render_auth_page()
        login_html = "\n".join(str(c[0][0]) for c in st_login.markdown.call_args_list)
        assert "AI Swara Coach" not in login_html

        # 2. Dashboard (Home)
        st_dash = _make_st_mock("dashboard", user)
        with patch.object(dashboard_ui, "st", st_dash):
            dashboard_ui.render_dashboard(user)
        dash_html = "\n".join(str(c[0][0]) for c in st_dash.markdown.call_args_list)
        assert "Accuracy Trends" in dash_html
        assert "Recent Practice" in dash_html
        for forbidden in ("AI Swara Coach", "Your Mistake", "How to Improve", "Next Practice"):
            assert forbidden not in dash_html

        # 3. Practice page
        st_prac = _make_st_mock("practice", user)
        with patch.object(app, "st", st_prac), patch.object(app, "mic_recorder_component", return_value=None):
            app.render_practice_page(user)
        select_labels = [c[0][0] for c in st_prac.selectbox.call_args_list]
        assert select_labels == ["Select Shruti / Tonic", "Target Swara", "Swara Variant"]
        shruti_opts = st_prac.selectbox.call_args_list[0].kwargs["options"]
        assert "1.5 Kattai (C#)" in shruti_opts
        for flat_token in ("Db", "Eb", "Gb", "Ab", "Bb"):
            assert all(flat_token not in opt for opt in shruti_opts)
        prac_html = "\n".join(str(c[0][0]) for c in st_prac.markdown.call_args_list)
        assert "Target Frequency Information" in prac_html
        assert "AI Swara Coach" not in prac_html

        # 4. History page
        st_hist = _make_st_mock("history", user)
        with patch.object(history_ui, "st", st_hist):
            history_ui.render_history_page(user)
        hist_html = "\n".join(str(c[0][0]) for c in st_hist.markdown.call_args_list)
        assert "1 Kattai (C)" in hist_html
        assert "AI Swara Coach" not in hist_html
        assert "View Saved AI Coaching Report" not in hist_html

        # 5. Progress page
        st_prog = _make_st_mock("progress", user)
        with patch.object(progress_ui, "st", st_prog):
            progress_ui.render_progress_page(user)
        prog_html = "\n".join(str(c[0][0]) for c in st_prog.markdown.call_args_list)
        assert "Overall Accuracy" in prog_html
        assert "AI Swara Coach" not in prog_html
    finally:
        with get_connection() as conn:
            conn.execute("DELETE FROM practice_sessions WHERE user_id = ?", (user["id"],))
            conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
            conn.commit()
