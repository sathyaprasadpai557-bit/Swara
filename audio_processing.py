"""Audio processing module for Carnatic Shruti Practice.

Provides audio ingestion, format validation, channel downmixing,
sample rate verification, clipping detection, silence detection,
and file size/duration safety limits.
Audio processing is strictly decoupled from the UI.
"""

from dataclasses import dataclass
import io
from pathlib import Path
from typing import Optional, Tuple, Union
import numpy as np
from scipy.signal import butter, sosfilt
import soundfile as sf


# Documented technical safety limits
MAX_AUDIO_FILE_BYTES: int = 15 * 1024 * 1024  # 15 MB
MAX_AUDIO_DURATION_SECONDS: float = 30.0      # 30 seconds for practice attempts


@dataclass
class AudioMetadata:
    """Metadata describing a loaded audio recording."""
    sample_rate: int
    duration_seconds: float
    channels: int
    total_samples: int
    peak_amplitude: float
    rms_energy: float
    is_silent: bool
    is_clipped: bool
    clipped_sample_count: int
    health_status: str
    health_message: str


def preprocess_audio(
    audio: np.ndarray,
    sample_rate: int,
    low_cutoff_hz: float = 50.0,
    high_cutoff_hz: float = 2400.0,
    target_peak: float = 0.85,
) -> np.ndarray:
    """Preprocess audio for pitch detection and intonation analysis.
    
    1. Removes DC offset (critical for laptop/USB microphones).
    2. Applies a gentle bandpass filter (50 Hz - 2400 Hz) to eliminate
       sub-audible rumbles, handling noise, electrical hum, and high-frequency hiss,
       while fully preserving human singing fundamentals (65 Hz - 1050 Hz).
    3. Gently normalizes quiet recordings to target_peak (0.85) to ensure
       reliable autocorrelation and pitch estimation for quiet voices.
    """
    if audio is None or len(audio) == 0:
        return np.array([], dtype=np.float32)

    data = audio.astype(np.float32).copy()

    # 1. DC offset removal
    data = data - float(np.mean(data))

    # 2. Bandpass filter (50 Hz to 2400 Hz or Nyquist limit)
    nyquist = sample_rate * 0.49
    high = min(high_cutoff_hz, nyquist - 50.0)
    low = max(20.0, min(low_cutoff_hz, high - 20.0))

    if high > low and len(data) >= 32:
        try:
            sos = butter(2, [low, high], btype="bandpass", fs=sample_rate, output="sos")
            data = sosfilt(sos, data).astype(np.float32)
        except Exception:
            # Fallback to mean-centering if filter design fails
            pass

    # 3. Peak normalization for non-silent audio
    peak = float(np.max(np.abs(data)))
    if peak > 1e-4 and peak < target_peak:
        scale = target_peak / peak
        # Limit amplification factor to 40x to avoid amplifying pure noise floors
        scale = min(scale, 40.0)
        data = data * scale

    return data.astype(np.float32)


def read_audio(
    file_or_bytes: Union[str, Path, io.BytesIO, bytes],
    silence_threshold_db: float = -40.0,
    clipping_threshold: float = 0.999,
    max_duration_seconds: float = MAX_AUDIO_DURATION_SECONDS,
) -> Tuple[np.ndarray, AudioMetadata]:
    """Read an audio file or bytes stream, validate format, and downmix to mono.
    
    IMPORTANT ARCHITECTURAL NOTES:
    - Preserves the true, actual sample rate of the audio source.
    - Stereo signals are averaged across channels to produce mono.
    - Inspects peak amplitude and counts clipped samples.
    - Note: Audio normalization CANNOT repair existing clipping distortion;
      clipped signals are flagged with an honest warning for the user.
    - Computes RMS energy and detects unvoiced/silent recordings.
    - Enforces file size and duration limits.
    
    Args:
        file_or_bytes: Path to file, BytesIO buffer, or raw bytes.
        silence_threshold_db: Threshold below which audio is flagged silent (default -40 dB).
        clipping_threshold: Absolute peak above which samples are considered clipped (default 0.999).
        max_duration_seconds: Maximum allowed duration in seconds (default 30.0s).
        
    Returns:
        Tuple of (mono_audio_array, AudioMetadata).
        
    Raises:
        ValueError: If audio data is empty, corrupt, exceeds limits, or unreadable.
    """
    # Check byte size if bytes or BytesIO
    if isinstance(file_or_bytes, np.ndarray):
        data = file_or_bytes
        sample_rate = 22050
    elif isinstance(file_or_bytes, bytes):
        if len(file_or_bytes) > MAX_AUDIO_FILE_BYTES:
            raise ValueError(f"Audio file size exceeds the 15 MB safety limit ({len(file_or_bytes) / 1024 / 1024:.1f} MB).")
        buffer = io.BytesIO(file_or_bytes)
        try:
            data, sample_rate = sf.read(buffer, dtype="float32")
        except Exception as exc:
            raise ValueError("This audio file could not be read. Please try another WAV or MP3 file.") from exc
    elif isinstance(file_or_bytes, io.BytesIO):
        size = file_or_bytes.getbuffer().nbytes
        if size > MAX_AUDIO_FILE_BYTES:
            raise ValueError(f"Audio file size exceeds the 15 MB safety limit ({size / 1024 / 1024:.1f} MB).")
        try:
            data, sample_rate = sf.read(file_or_bytes, dtype="float32")
        except Exception as exc:
            raise ValueError("This audio file could not be read. Please try another WAV or MP3 file.") from exc
    elif isinstance(file_or_bytes, (str, Path)):
        p = Path(file_or_bytes)
        if p.is_file() and p.stat().st_size > MAX_AUDIO_FILE_BYTES:
            raise ValueError(f"Audio file size exceeds the 15 MB safety limit ({p.stat().st_size / 1024 / 1024:.1f} MB).")
        try:
            data, sample_rate = sf.read(str(p), dtype="float32")
        except Exception as exc:
            raise ValueError("This audio file could not be read. Please try another WAV or MP3 file.") from exc
    else:
        try:
            data, sample_rate = sf.read(file_or_bytes, dtype="float32")
        except Exception as exc:
            raise ValueError("This audio file could not be read. Please try another WAV or MP3 file.") from exc

    if data is None or len(data) == 0:
        raise ValueError("Audio recording is completely empty (0 samples).")

    # Inspect channels and downmix to mono if multi-channel
    if data.ndim == 1:
        channels = 1
        mono_data = data
    elif data.ndim == 2:
        channels = data.shape[1]
        # Average across channels
        mono_data = np.mean(data, axis=1)
    else:
        raise ValueError("This audio file could not be read. Please try another WAV or MP3 file.")

    total_samples = len(mono_data)
    duration_seconds = float(total_samples / sample_rate)

    if duration_seconds > max_duration_seconds:
        # Enforce technical safety limit by trimming to max_duration
        total_samples = int(max_duration_seconds * sample_rate)
        mono_data = mono_data[:total_samples]
        duration_seconds = max_duration_seconds

    # Peak amplitude and clipping inspection
    peak_amplitude = float(np.max(np.abs(mono_data))) if total_samples > 0 else 0.0
    clipped_samples = int(np.sum(np.abs(mono_data) >= clipping_threshold))
    is_clipped = clipped_samples > 0

    # RMS energy & silence inspection
    rms_energy = float(np.sqrt(np.mean(mono_data ** 2))) if total_samples > 0 else 0.0
    
    if rms_energy > 1e-9:
        rms_db = float(20.0 * np.log10(rms_energy))
    else:
        rms_db = -120.0
        
    is_silent = rms_db < silence_threshold_db or peak_amplitude < 0.001

    if is_silent:
        health_status = "silent"
        health_message = "Audio signal is silent or near-zero energy."
    elif is_clipped:
        health_status = "clipped"
        health_message = (
            f"Audio contains {clipped_samples} clipped samples. "
            "(Note: Normalization cannot restore clipped peaks)."
        )
    else:
        health_status = "healthy"
        health_message = f"Audio valid ({duration_seconds:.2f}s at {sample_rate} Hz)."

    metadata = AudioMetadata(
        sample_rate=sample_rate,
        duration_seconds=round(duration_seconds, 3),
        channels=channels,
        total_samples=total_samples,
        peak_amplitude=round(peak_amplitude, 4),
        rms_energy=round(rms_energy, 4),
        is_silent=is_silent,
        is_clipped=is_clipped,
        clipped_sample_count=clipped_samples,
        health_status=health_status,
        health_message=health_message,
    )

    return mono_data, metadata
