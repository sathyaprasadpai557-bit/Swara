"""Unit tests for input validation module in Shruti Practice.

Tests discrimination between usable sustained singing and silence, background noise,
brief spoken words, ordinary spoken sentences, and edge cases.
"""

import math
import numpy as np
import pytest

from input_validation import (
    ValidationOutcome,
    extract_continuous_segments,
    validate_practice_attempt,
)
from pitch_estimation import estimate_pitch_pyin


def make_sine_audio(freq_hz: float, duration_sec: float, sr: int = 22050, amp: float = 0.5) -> np.ndarray:
    """Generate a steady sine wave (simulating a clean sustained sung vowel)."""
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    return (amp * np.sin(2 * np.pi * freq_hz * t)).astype(np.float32)


def make_fragmented_speech_audio(sr: int = 22050) -> np.ndarray:
    """Simulate ordinary speech: 4 short spoken syllables (150ms each) separated by unvoiced gaps (100ms).
    Also includes pitch inflection across syllables (180 Hz, 240 Hz, 160 Hz, 210 Hz).
    """
    total_sec = 1.8
    total_samples = int(sr * total_sec)
    audio = np.zeros(total_samples, dtype=np.float32)
    
    syllables = [
        (0.1, 0.15, 180.0),
        (0.35, 0.15, 240.0),
        (0.60, 0.15, 160.0),
        (0.90, 0.20, 210.0),
    ]
    for start_t, dur_t, f_hz in syllables:
        start_idx = int(start_t * sr)
        dur_samples = int(dur_t * sr)
        t = np.linspace(0, dur_t, dur_samples, endpoint=False)
        audio[start_idx : start_idx + dur_samples] = 0.4 * np.sin(2 * np.pi * f_hz * t)
    
    return audio


def test_validation_silence():
    """Verify that silent audio is flagged as silence_or_no_usable_voice."""
    sr = 22050
    audio = np.zeros(int(sr * 1.5), dtype=np.float32)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
    )
    assert report.outcome == ValidationOutcome.SILENCE_OR_NO_VOICE
    assert report.is_valid_attempt is False
    assert "No usable voice detected" in report.user_message


def test_validation_brief_spoken_swara_name():
    """Verify that a brief spoken word (< 0.5s hold, e.g. saying 'Sa' in 200ms) is rejected as speech."""
    sr = 22050
    # 200 ms spoken burst inside 1.2s recording
    audio = np.zeros(int(sr * 1.2), dtype=np.float32)
    burst = make_sine_audio(freq_hz=220.0, duration_sec=0.20, sr=sr)
    audio[int(sr * 0.2) : int(sr * 0.2) + len(burst)] = burst

    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
        min_sustained_seconds=0.50,
    )
    assert report.is_valid_attempt is False
    assert report.outcome in (ValidationOutcome.UNSUITABLE_OR_SPEECH, ValidationOutcome.INSUFFICIENT_AUDIO)
    assert "Please sing one sustained swara" in report.user_message or "Could not confirm" in report.user_message


def test_validation_fragmented_speech_rejected():
    """Verify that ordinary multi-syllable speech without any 0.5s sustained segment is flagged as speech."""
    sr = 22050
    audio = make_fragmented_speech_audio(sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
        min_sustained_seconds=0.50,
    )
    assert report.is_valid_attempt is False
    assert report.outcome == ValidationOutcome.UNSUITABLE_OR_SPEECH
    assert "Please sing one sustained swara instead of speaking" in report.user_message


def test_validation_sustained_correct_note_accepted():
    """Verify that a steady 1.5s sustained note at target pitch is validated as valid_sustained_attempt."""
    sr = 22050
    audio = make_sine_audio(freq_hz=261.63, duration_sec=1.5, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
    )
    assert report.outcome == ValidationOutcome.VALID_SUSTAINED
    assert report.is_valid_attempt is True
    assert report.candidate_segment is not None
    assert report.candidate_segment.duration_seconds >= 0.50


def test_validation_sustained_wrong_note_is_valid_attempt():
    """CRITICAL TEST: Verify that singing a sustained WRONG note (e.g. 392 Hz when target is 261.63 Hz)
    is ACCEPTED as a valid sustained singing attempt, NOT rejected as speech!
    """
    sr = 22050
    # Singer sustains Panchamam (392.00 Hz) steadily for 1.5s
    audio = make_sine_audio(freq_hz=392.00, duration_sec=1.5, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
    )
    assert report.outcome == ValidationOutcome.VALID_SUSTAINED
    assert report.is_valid_attempt is True
    assert report.candidate_segment.duration_seconds >= 0.50


def test_validation_octave_error_is_valid_attempt():
    """CRITICAL TEST: Verify that singing an octave error (523.26 Hz) is accepted as a valid singing attempt."""
    sr = 22050
    audio = make_sine_audio(freq_hz=523.26, duration_sec=1.5, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
    )
    assert report.outcome == ValidationOutcome.VALID_SUSTAINED
    assert report.is_valid_attempt is True


def test_validation_beginner_imperfect_singing_accepted():
    """Verify that beginner singing with mild natural waver and drift (+-15 cents) is accepted."""
    sr = 22050
    dur = 1.2
    total_samples = int(sr * dur)
    t = np.linspace(0, dur, total_samples, endpoint=False)
    # Pitch wavering slowly around 261.63 Hz: 261.63 + 2.0 * sin(2*pi*5*t)
    instantaneous_freq = 261.63 + 2.0 * np.sin(2 * np.pi * 5.0 * t)
    phase = 2 * np.pi * np.cumsum(instantaneous_freq) / sr
    audio = (0.5 * np.sin(phase)).astype(np.float32)

    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
    )
    assert report.outcome == ValidationOutcome.VALID_SUSTAINED
    assert report.is_valid_attempt is True


def test_validation_held_spoken_vowel_accepted():
    """Documented limitation test: verify that a steadily held vowel (even if spoken) is accepted
    because acoustically it is physically indistinguishable from a sung vowel.
    """
    sr = 22050
    audio = make_sine_audio(freq_hz=160.0, duration_sec=1.2, sr=sr)
    tracking = estimate_pitch_pyin(audio, sample_rate=sr)
    report = validate_practice_attempt(
        audio_mono=audio,
        sample_rate=sr,
        voiced_mask=tracking.voiced_mask,
        f0_hz=tracking.f0_hz,
        hop_length=tracking.hop_length,
    )
    assert report.outcome == ValidationOutcome.VALID_SUSTAINED
    assert report.is_valid_attempt is True
