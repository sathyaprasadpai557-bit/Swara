"""Tests for the Swara Analysis Result popup without AI Swara Coach."""

import html as py_html
import unittest.mock as mock

import numpy as np


def test_accuracy_popup_html_escaping_and_no_ai_coach():
    """Verify popup escapes error HTML cleanly and contains zero AI Swara Coach cards."""
    import app
    from evaluation import SwaraEvaluationReport

    assert hasattr(app, "html")
    assert getattr(app, "html") is py_html
    assert callable(app.html.escape)
    assert not isinstance(app.html, str)

    rep_valid = SwaraEvaluationReport(
        target_swara_label="Sa (Shadjam)",
        target_hz=261.63,
        tonic_hz=261.63,
        is_valid_attempt=True,
        user_alert_message=None,
        evidence_reason=None,
        detected_swara="Sa",
        detected_western_note="C4",
        pitch_accuracy_percent=94.5,
        pitch_difference_cents=1.5,
        simple_result="Excellent",
        simple_stability="Steady",
        mean_absolute_cents=1.5,
        representative_cents=1.5,
        representative_hz=261.8,
        cents_stability_std=8.2,
        pitch_direction="In Tune",
        stability_description="Excellent stability",
        voiced_duration_seconds=3.2,
        evaluated_segment_duration=3.2,
        voiced_coverage_percent=98.0,
        timestamps_seconds=np.array([0.0, 0.5, 1.0]),
        cents_contour=np.array([1.0, 1.5, 1.2]),
        feedback_message="Great job!",
    )

    with mock.patch.object(app.st, "html") as mock_html, \
         mock.patch.object(app.st, "button", return_value=False), \
         mock.patch.object(app.st, "columns", return_value=[mock.MagicMock(), mock.MagicMock()]), \
         mock.patch.object(app.st, "plotly_chart"):
        fn = getattr(app.show_accuracy_popup, "__wrapped__", app.show_accuracy_popup)
        fn(report=rep_valid, audio_bytes=b"fake-audio", user_id=1)
        rendered = "\n".join(str(call[0][0]) for call in mock_html.call_args_list)
        assert "94.5%" in rendered
        assert "AI Swara Coach" not in rendered
        assert "Your Mistake" not in rendered
        assert "How to Improve" not in rendered
        assert "Next Practice" not in rendered

        rep_invalid = SwaraEvaluationReport(
            target_swara_label="Sa (Shadjam)",
            target_hz=261.63,
            tonic_hz=261.63,
            is_valid_attempt=False,
            user_alert_message="Alert <script> & test",
            evidence_reason="Low SNR < 5dB",
            detected_swara="None",
            detected_western_note="--",
            pitch_accuracy_percent=None,
            pitch_difference_cents=None,
            simple_result="Unable to Analyse",
            simple_stability="--",
            mean_absolute_cents=None,
            representative_cents=None,
            representative_hz=0.0,
            cents_stability_std=0.0,
            pitch_direction=None,
            stability_description="--",
            voiced_duration_seconds=0.2,
            evaluated_segment_duration=0.2,
            voiced_coverage_percent=10.0,
            timestamps_seconds=np.array([0.0]),
            cents_contour=np.array([0.0]),
            feedback_message="Try again",
        )
        fn(report=rep_invalid, audio_bytes=None, user_id=1)
        err_calls = [call[0][0] for call in mock_html.call_args_list if "Alert" in str(call[0][0])]
        assert len(err_calls) > 0
        assert "<script>" not in err_calls[0]
        assert "&lt;script&gt;" in err_calls[0]


def test_show_accuracy_popup_order_and_metrics_without_coach():
    """Verify popup renders accuracy score, pitch metrics, and pitch contour without AI Coach cards."""
    import app
    from evaluation import SwaraEvaluationReport

    contour = np.array([-10.0, -5.0, -2.0, 0.0, 1.0, 0.5, -1.0])
    times = np.linspace(0.0, 3.0, len(contour))

    rep = SwaraEvaluationReport(
        target_swara_label="Sa (Shadjam)",
        target_hz=261.63,
        tonic_hz=261.63,
        is_valid_attempt=True,
        user_alert_message=None,
        evidence_reason=None,
        detected_swara="Sa",
        detected_western_note="C4",
        pitch_accuracy_percent=92.5,
        pitch_difference_cents=-3.0,
        simple_result="Excellent",
        simple_stability="Good",
        mean_absolute_cents=10.9,
        representative_cents=-3.0,
        representative_hz=261.2,
        cents_stability_std=11.0,
        pitch_direction="In Tune",
        stability_description="Good stability",
        voiced_duration_seconds=4.0,
        evaluated_segment_duration=4.0,
        voiced_coverage_percent=100.0,
        timestamps_seconds=times,
        cents_contour=contour,
        feedback_message="Centered well on Shadjam.",
    )

    with mock.patch.object(app.st, "html") as mock_html, \
         mock.patch.object(app.st, "button", return_value=False) as mock_btn, \
         mock.patch.object(app.st, "columns", return_value=[mock.MagicMock(), mock.MagicMock()]), \
         mock.patch.object(app.st, "plotly_chart") as mock_plot:
        fn = getattr(app.show_accuracy_popup, "__wrapped__", app.show_accuracy_popup)
        fn(report=rep, audio_bytes=None, user_id=1)

        rendered = "\n".join(str(call[0][0]) for call in mock_html.call_args_list)
        assert "92.5%" in rendered
        assert "Excellent" in rendered
        assert "Target Swara:" in rendered
        assert "Detected" in rendered
        assert "Deviation" in rendered
        assert "Stability" in rendered
        assert "Pitch Contour" in rendered
        assert "Cyan: Your Voice" in rendered
        assert "Gold: Target Swara" in rendered
        assert "```" not in rendered

        for forbidden in ("Your AI Swara Coach", "Your Mistake:", "How to Improve:", "Next Practice:", "swara-coach-anim"):
            assert forbidden not in rendered

        idx_acc = rendered.index("92.5%")
        idx_status = rendered.index("Excellent")
        idx_target = rendered.index("Target Swara:")
        idx_graph = rendered.index("Pitch Contour")
        assert idx_acc < idx_status < idx_target < idx_graph

        assert mock_plot.call_count == 1
        btn_labels = [call[0][0] for call in mock_btn.call_args_list]
        assert btn_labels == ["Practice Again", "Close"]
