"""Unit tests for pitch estimation and intonation evaluation in Shruti Practice."""

import math
import numpy as np
import pytest

from evaluation import evaluate_swara_attempt
from input_validation import validate_practice_attempt
from pitch_estimation import estimate_pitch_pyin


def generate_tone(freq_hz: float, duration_sec: float = 1.5, sr: int = 22050, amp: float = 0.5) -> np.ndarray:
    """Generate a clean synthetic sine tone."""
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    return (amp * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


def test_pitch_tracking_on_sa_fundamental():
    """Verify librosa.pyin accurately estimates pitch of a 261.63 Hz test tone."""
    sr = 22050
    audio = generate_tone(freq_hz=261.63, duration_sec=1.2, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    
    assert tracking.is_reliable is True
    assert tracking.voiced_frame_count > 0
    valid_f0 = tracking.f0_hz[tracking.voiced_mask]
    median_f0 = float(np.median(valid_f0))
    assert abs(median_f0 - 261.63) < 1.0


def test_evaluation_in_tune_attempt():
    """Verify that a note matching the target frequency evaluates as 'In Tune' with high score."""
    sr = 22050
    target_hz = 261.63
    audio = generate_tone(freq_hz=target_hz, duration_sec=1.5, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    val = validate_practice_attempt(audio, sr, tracking.voiced_mask, tracking.f0_hz, tracking.hop_length)
    report = evaluate_swara_attempt(tracking, val, target_hz=target_hz, tonic_hz=target_hz)
    
    assert report.is_valid_attempt is True
    assert abs(report.representative_cents) < 5.0
    assert "In Tune" in report.pitch_direction
    assert report.pitch_accuracy_percent > 95.0


def test_evaluation_sharp_attempt():
    """Verify that singing sharp (e.g. 270 Hz vs 261.63 Hz target) is detected as 'Sharp'."""
    sr = 22050
    target_hz = 261.63
    sung_hz = 270.0
    audio = generate_tone(freq_hz=sung_hz, duration_sec=1.2, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    val = validate_practice_attempt(audio, sr, tracking.voiced_mask, tracking.f0_hz, tracking.hop_length)
    report = evaluate_swara_attempt(tracking, val, target_hz=target_hz, tonic_hz=target_hz)
    
    assert report.is_valid_attempt is True
    assert report.representative_cents > 20.0
    assert "Sharp" in report.pitch_direction


def test_evaluation_flat_attempt():
    """Verify that singing flat (e.g. 250 Hz vs 261.63 Hz target) is detected as 'Flat'."""
    sr = 22050
    target_hz = 261.63
    sung_hz = 250.0
    audio = generate_tone(freq_hz=sung_hz, duration_sec=1.2, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    val = validate_practice_attempt(audio, sr, tracking.voiced_mask, tracking.f0_hz, tracking.hop_length)
    report = evaluate_swara_attempt(tracking, val, target_hz=target_hz, tonic_hz=target_hz)
    
    assert report.is_valid_attempt is True
    assert report.representative_cents < -20.0
    assert "Flat" in report.pitch_direction


def test_evaluation_octave_error_not_folded():
    """Verify that an octave shift (523.26 Hz) produces ~+1200 cents and 0% score."""
    sr = 22050
    target_hz = 261.63
    upper_octave_hz = 523.26
    audio = generate_tone(freq_hz=upper_octave_hz, duration_sec=1.2, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    val = validate_practice_attempt(audio, sr, tracking.voiced_mask, tracking.f0_hz, tracking.hop_length)
    report = evaluate_swara_attempt(tracking, val, target_hz=target_hz, tonic_hz=target_hz)
    
    assert report.is_valid_attempt is True
    assert 1150.0 < report.representative_cents < 1250.0
    assert report.pitch_accuracy_percent == 0.0
    assert "Tara Sthayi" in report.feedback_message
