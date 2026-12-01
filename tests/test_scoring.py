"""Unit tests for the blended practice scoring formula in Shruti Practice.

Formula:
    E = mean absolute cents error on evaluated sustained segment
    sigma = cents stability standard deviation
    combined_penalty = (E * 0.8) + (sigma * 0.2)
    pitch_score = max(0.0, min(100.0, 100.0 - combined_penalty))
"""

import math
import numpy as np
import pytest

from evaluation import evaluate_swara_attempt
from input_validation import (
    ContinuousSegment,
    ValidationOutcome,
    ValidationReport,
)
from pitch_estimation import PitchTrackingResult


def make_mock_attempt(cents_errors: np.ndarray, target_hz: float = 261.63, is_valid: bool = True) -> tuple:
    """Create a mock tracking result and validation report with specified cents errors."""
    count = len(cents_errors)
    times = np.linspace(0, 1.0, count)
    # f0 = target_hz * 2**(cents / 1200)
    f0 = target_hz * (2.0 ** (cents_errors / 1200.0))
    
    seg = ContinuousSegment(
        start_frame=0,
        end_frame=count - 1,
        frame_count=count,
        duration_seconds=1.0,
        f0_values=f0,
        mean_f0_hz=float(np.mean(f0)),
        std_f0_hz=float(np.std(f0)),
        semitone_spread=0.5,
        max_pitch_jump_rate=5.0,
    )
    
    val_report = ValidationReport(
        outcome=ValidationOutcome.VALID_SUSTAINED if is_valid else ValidationOutcome.UNSUITABLE_OR_SPEECH,
        is_valid_attempt=is_valid,
        user_message="Valid" if is_valid else "Please sing one sustained swara",
        evidence_reason="Test mock",
        total_audio_duration=1.0,
        total_voiced_duration=1.0,
        voiced_coverage_ratio=1.0,
        longest_segment_duration=1.0,
        candidate_segment=seg if is_valid else None,
    )
    
    tracking = PitchTrackingResult(
        f0_hz=f0,
        raw_f0_hz=f0,
        voiced_mask=np.ones(count, dtype=bool),
        voiced_probabilities=np.ones(count, dtype=float),
        timestamps_seconds=times,
        sample_rate=22050,
        hop_length=512,
        frame_length=2048,
        fmin_hz=65.4,
        fmax_hz=1046.5,
        voiced_frame_count=count,
        total_frame_count=count,
        voiced_duration_seconds=1.0,
        voiced_coverage_ratio=1.0,
        is_reliable=is_valid,
        unreliable_reason=None,
    )
    return tracking, val_report


def test_scoring_zero_error_gives_100():
    """Verify E = 0 cents, sigma = 0 -> pitch_score = 100.0%."""
    cents = np.zeros(20)
    tracking, val_report = make_mock_attempt(cents)
    report = evaluate_swara_attempt(tracking, val_report, target_hz=261.63, tonic_hz=261.63)
    
    assert report.is_valid_attempt is True
    assert math.isclose(report.pitch_accuracy_percent, 100.0, abs_tol=1e-3)
    assert math.isclose(report.mean_absolute_cents, 0.0, abs_tol=1e-3)
    assert report.detected_swara == "Sa"
    assert report.detected_western_note == "C4"
    assert report.simple_result == "Excellent"
    assert report.simple_stability == "Excellent"


def test_scoring_blended_penalty_25_cents():
    """Verify E = 25 cents, sigma = 0 -> combined penalty = 25 * 0.8 = 20 -> score = 80.0%."""
    cents = np.full(20, 25.0)
    tracking, val_report = make_mock_attempt(cents)
    report = evaluate_swara_attempt(tracking, val_report, target_hz=261.63, tonic_hz=261.63)
    
    assert report.is_valid_attempt is True
    assert math.isclose(report.pitch_accuracy_percent, 80.0, abs_tol=1e-3)
    assert math.isclose(report.mean_absolute_cents, 25.0, abs_tol=1e-3)
    assert report.simple_result == "Good"


def test_scoring_blended_penalty_with_stability():
    """Verify combined penalty: 100 - (E * 0.8) - (sigma * 0.2)."""
    # Create alternating cents [10, 20, 10, 20...] -> mean = 15, std = 5.1299
    cents = np.array([10.0, 20.0] * 10)
    tracking, val_report = make_mock_attempt(cents)
    report = evaluate_swara_attempt(tracking, val_report, target_hz=261.63, tonic_hz=261.63)
    
    e = float(np.mean(np.abs(cents)))
    sigma = float(np.std(cents, ddof=1))
    expected = max(0.0, min(100.0, 100.0 - (e * 0.8) - (sigma * 0.2)))
    
    assert report.is_valid_attempt is True
    assert math.isclose(report.pitch_accuracy_percent, round(expected, 1), abs_tol=1e-1)


def test_scoring_high_error_clamps_at_zero():
    """Verify large deviation (e.g. 150 cents or octave error) clamps at 0.0%."""
    cents = np.full(20, 150.0)
    tracking, val_report = make_mock_attempt(cents)
    report = evaluate_swara_attempt(tracking, val_report, target_hz=261.63, tonic_hz=261.63)
    
    assert report.is_valid_attempt is True
    assert math.isclose(report.pitch_accuracy_percent, 0.0, abs_tol=1e-3)
    assert math.isclose(report.mean_absolute_cents, 150.0, abs_tol=1e-3)
    assert report.simple_result == "Needs Improvement"


def test_scoring_invalid_attempt_suppresses_score():
    """Verify that an invalid attempt sets result to 'Unable to Analyse' and does NOT output a score."""
    cents = np.zeros(20)
    tracking, val_report = make_mock_attempt(cents, is_valid=False)
    report = evaluate_swara_attempt(tracking, val_report, target_hz=261.63, tonic_hz=261.63)
    
    assert report.is_valid_attempt is False
    assert report.pitch_accuracy_percent is None
    assert report.mean_absolute_cents is None
    assert report.simple_result == "Unable to Analyse"
    assert "Unable to analyse this audio" in report.user_alert_message

