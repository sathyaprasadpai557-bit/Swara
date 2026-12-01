"""Comprehensive test suite for swara recording, noise filtering, and edge cases.

Implements all 9 test cases required by the specification:
1. Clear sustained swara recording.
2. Quiet sustained swara recording.
3. Sustained swara with background conversation.
4. Sustained swara with fan noise.
5. Uploaded reference Sa WAV audio.
6. Uploaded slightly detuned Sa audio.
7. Recording containing only silence.
8. Recording containing only background speech.
9. Very short recording.
"""

import io
import math
import numpy as np
import pytest
import soundfile as sf

from audio_processing import preprocess_audio, read_audio
from evaluation import evaluate_swara_attempt
from input_validation import ValidationOutcome, validate_practice_attempt
from pitch_estimation import estimate_pitch_pyin


def make_sine_swara(freq_hz: float = 261.63, duration_sec: float = 1.8, sr: int = 22050, amp: float = 0.5) -> np.ndarray:
    """Generate a clean synthetic swara tone."""
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    return (amp * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


def test_case_1_clear_sustained_swara_recording():
    """Test 1: Clear sustained swara recording evaluated accurately."""
    sr = 22050
    audio = make_sine_swara(freq_hz=261.63, duration_sec=1.8, sr=sr, amp=0.6)
    proc = preprocess_audio(audio, sr)
    tracking = estimate_pitch_pyin(proc, sr)
    val = validate_practice_attempt(proc, sr, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63, target_swara_label="Sa (Shadjam)")

    assert report.is_valid_attempt is True
    assert report.pitch_accuracy_percent is not None
    assert report.pitch_accuracy_percent >= 90.0
    assert report.simple_result == "Excellent"
    assert "In Tune" in report.pitch_direction
    assert abs(report.pitch_difference_cents) < 5.0
    assert report.detected_swara == "Sa"


def test_case_2_quiet_sustained_swara_recording():
    """Test 2: Quiet sustained swara recording (low amplitude voice) is not rejected as silence."""
    sr = 22050
    # Quiet voice with peak amplitude 0.02 (~ -34 dBFS)
    audio = make_sine_swara(freq_hz=261.63, duration_sec=1.5, sr=sr, amp=0.02)
    proc = preprocess_audio(audio, sr)
    tracking = estimate_pitch_pyin(proc, sr)
    val = validate_practice_attempt(proc, sr, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    assert report.is_valid_attempt is True
    assert report.pitch_accuracy_percent is not None
    assert report.pitch_accuracy_percent >= 85.0
    assert report.detected_swara == "Sa"


def test_case_3_sustained_swara_with_background_conversation():
    """Test 3: Sustained swara with background conversational chatter is reliably detected."""
    sr = 22050
    dur = 2.0
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    voice = (0.25 * np.sin(2 * np.pi * 261.63 * t)).astype(np.float32)

    # Simulate background conversation (frequency-modulated bursty speech chatter)
    chatter = 0.05 * np.sin(2 * np.pi * (150.0 + 80.0 * np.sin(2 * np.pi * 3.5 * t)) * t)
    # Add random bursty gaps
    burst_mask = (np.sin(2 * np.pi * 2.0 * t) > 0.2).astype(float)
    chatter = (chatter * burst_mask).astype(np.float32)

    combined = voice + chatter
    proc = preprocess_audio(combined, sr)
    tracking = estimate_pitch_pyin(proc, sr)
    val = validate_practice_attempt(proc, sr, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    assert report.is_valid_attempt is True
    assert report.detected_swara == "Sa"
    assert abs(report.representative_hz - 261.63) < 4.0


def test_case_4_sustained_swara_with_fan_noise():
    """Test 4: Sustained swara with low-frequency rumble/fan noise."""
    sr = 22050
    dur = 2.0
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    voice = (0.3 * np.sin(2 * np.pi * 261.63 * t)).astype(np.float32)

    # Fan noise: strong sub-60Hz rumble + broadband noise
    fan_rumble = 0.12 * np.sin(2 * np.pi * 42.0 * t) + 0.08 * np.sin(2 * np.pi * 30.0 * t)
    hiss = np.random.normal(0, 0.02, len(voice)).astype(np.float32)
    noisy_audio = voice + fan_rumble + hiss

    proc = preprocess_audio(noisy_audio, sr)
    tracking = estimate_pitch_pyin(proc, sr)
    val = validate_practice_attempt(proc, sr, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    assert report.is_valid_attempt is True
    assert report.detected_swara == "Sa"
    assert abs(report.representative_hz - 261.63) < 3.0


def test_case_5_uploaded_reference_sa_wav_audio():
    """Test 5: Uploaded reference Sa WAV file decodes and evaluates identically."""
    sr = 22050
    audio = make_sine_swara(freq_hz=261.63, duration_sec=1.5, sr=sr, amp=0.5)

    # Encode to in-memory WAV
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV", subtype="PCM_16")
    wav_bytes = buf.getvalue()

    mono_data, meta = read_audio(wav_bytes)
    assert meta.sample_rate == sr
    assert meta.duration_seconds >= 1.4

    proc = preprocess_audio(mono_data, meta.sample_rate)
    tracking = estimate_pitch_pyin(proc, meta.sample_rate)
    val = validate_practice_attempt(proc, meta.sample_rate, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    assert report.is_valid_attempt is True
    assert report.detected_swara == "Sa"
    assert report.pitch_accuracy_percent >= 95.0


def test_case_6_uploaded_slightly_detuned_sa_audio():
    """Test 6: Uploaded slightly detuned Sa audio (~265 Hz, ~+22 cents sharp)."""
    sr = 22050
    # 265.0 Hz vs 261.63 Hz = +22.1 cents sharp
    sung_hz = 265.0
    audio = make_sine_swara(freq_hz=sung_hz, duration_sec=1.5, sr=sr, amp=0.5)

    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV", subtype="PCM_16")
    wav_bytes = buf.getvalue()

    mono_data, meta = read_audio(wav_bytes)
    proc = preprocess_audio(mono_data, meta.sample_rate)
    tracking = estimate_pitch_pyin(proc, meta.sample_rate)
    val = validate_practice_attempt(proc, meta.sample_rate, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    assert report.is_valid_attempt is True
    assert report.detected_swara == "Sa"
    assert "Sharp" in report.pitch_direction
    assert 18.0 <= report.pitch_difference_cents <= 26.0


def test_case_7_recording_containing_only_silence():
    """Test 7: Recording containing only silence is properly rejected with a friendly message."""
    sr = 22050
    silent_audio = np.zeros(int(sr * 1.5), dtype=np.float32)

    mono_data, meta = read_audio(silent_audio)
    assert meta.is_silent is True

    proc = preprocess_audio(mono_data, sr)
    tracking = estimate_pitch_pyin(proc, sr)
    val = validate_practice_attempt(proc, sr, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    assert report.is_valid_attempt is False
    assert report.pitch_accuracy_percent is None
    assert report.simple_result == "Unable to Analyse"
    assert "Unable to analyse this audio" in report.user_alert_message


def test_case_8_recording_containing_only_background_speech():
    """Test 8: Recording containing only background speech (rapid pitch leaps) is rejected."""
    sr = 22050
    dur = 2.0
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    # Speech modulation: fast pitch glides across 10 semitones with pauses
    f_inst = 180.0 + 90.0 * np.sin(2 * np.pi * 4.0 * t)
    phase = 2 * np.pi * np.cumsum(f_inst) / sr
    speech = (0.4 * np.sin(phase)).astype(np.float32)

    # Insert gaps between syllables
    gap_mask = (np.sin(2 * np.pi * 3.0 * t) > -0.2).astype(float)
    speech = (speech * gap_mask).astype(np.float32)

    proc = preprocess_audio(speech, sr)
    tracking = estimate_pitch_pyin(proc, sr)
    val = validate_practice_attempt(proc, sr, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    # Either rejected as speech/fragmented or invalid sustained attempt
    assert (report.is_valid_attempt is False) or (val.outcome == ValidationOutcome.UNSUITABLE_OR_SPEECH)
    assert report.pitch_accuracy_percent is None or "Needs Improvement" in report.simple_result


def test_case_9_very_short_recording():
    """Test 9: Very short recording (< 0.3s) is rejected with helpful guidance."""
    sr = 22050
    short_audio = make_sine_swara(freq_hz=261.63, duration_sec=0.20, sr=sr, amp=0.5)

    proc = preprocess_audio(short_audio, sr)
    tracking = estimate_pitch_pyin(proc, sr)
    val = validate_practice_attempt(proc, sr, tracking.voiced_mask, tracking.f0_hz)
    report = evaluate_swara_attempt(tracking, val, target_hz=261.63, tonic_hz=261.63)

    assert report.is_valid_attempt is False
    assert val.outcome == ValidationOutcome.INSUFFICIENT_AUDIO
    assert report.pitch_accuracy_percent is None
    assert "Unable to analyse this audio" in report.user_alert_message
