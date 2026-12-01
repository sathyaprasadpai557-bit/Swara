"""Unit tests for audio processing in Shruti Practice.

Uses labelled synthetic test fixtures (sine waves, silence, and clipped signals).
Tests both WAV and MP3 decoding.
"""

import io
from pathlib import Path
import pytest
import numpy as np
import soundfile as sf

from audio_processing import AudioMetadata, read_audio


def make_synthetic_audio(
    frequency_hz: float = 261.63,
    duration_seconds: float = 1.5,
    sample_rate: int = 22050,
    amplitude: float = 0.5,
    channels: int = 1,
    clip: bool = False,
    silent: bool = False,
    audio_format: str = "WAV",
) -> io.BytesIO:
    """Generate a labelled synthetic audio buffer (WAV or MP3) for testing."""
    total_samples = int(sample_rate * duration_seconds)
    t = np.linspace(0, duration_seconds, total_samples, endpoint=False)

    if silent:
        audio = np.zeros(total_samples, dtype=np.float32)
    else:
        audio = (amplitude * np.sin(2 * np.pi * frequency_hz * t)).astype(np.float32)

    if clip:
        audio = np.clip(audio * 4.0, -1.0, 1.0)

    if channels == 2:
        audio = np.column_stack([audio, audio * 0.9])

    buf = io.BytesIO()
    if audio_format.upper() == "MP3":
        sf.write(buf, audio, sample_rate, format="MP3")
    else:
        sf.write(buf, audio, sample_rate, format="WAV", subtype="PCM_16")
    buf.seek(0)
    return buf


def test_read_audio_valid_wav_mono():
    """Verify decoding of valid mono WAV audio."""
    sr = 22050
    dur = 1.5
    wav_buf = make_synthetic_audio(frequency_hz=261.63, duration_seconds=dur, sample_rate=sr, audio_format="WAV")
    mono_data, meta = read_audio(wav_buf)
    
    assert isinstance(meta, AudioMetadata)
    assert meta.sample_rate == sr
    assert abs(meta.duration_seconds - dur) <= 0.05
    assert meta.channels == 1
    assert meta.is_silent is False
    assert meta.is_clipped is False
    assert meta.health_status == "healthy"


def test_read_audio_valid_mp3():
    """Verify decoding of valid MP3 audio in the local environment."""
    sr = 22050
    dur = 1.5
    mp3_buf = make_synthetic_audio(frequency_hz=261.63, duration_seconds=dur, sample_rate=sr, audio_format="MP3")
    mono_data, meta = read_audio(mp3_buf)
    
    assert isinstance(meta, AudioMetadata)
    assert meta.sample_rate == sr
    assert meta.is_silent is False
    assert len(mono_data) > 0


def test_read_audio_stereo_downmix():
    """Verify stereo audio is averaged to a 1D mono array."""
    wav_buf = make_synthetic_audio(frequency_hz=300.0, channels=2)
    mono_data, meta = read_audio(wav_buf)
    assert mono_data.ndim == 1
    assert meta.channels == 2


def test_read_audio_silence_detection():
    """Verify silent recordings are flagged."""
    wav_buf = make_synthetic_audio(silent=True)
    mono_data, meta = read_audio(wav_buf)
    assert meta.is_silent is True
    assert meta.health_status == "silent"


def test_read_audio_clipping_detection():
    """Verify clipped recordings are flagged."""
    wav_buf = make_synthetic_audio(clip=True)
    mono_data, meta = read_audio(wav_buf)
    assert meta.is_clipped is True
    assert meta.clipped_sample_count > 0


def test_read_audio_empty_fails():
    """Verify ValueError is raised on empty buffer."""
    with pytest.raises(ValueError):
        read_audio(io.BytesIO())
