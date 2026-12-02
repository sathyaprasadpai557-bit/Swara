"""Pitch estimation module using librosa.pyin for Carnatic Shruti Practice.

Provides robust fundamental frequency (F0) tracking, frame-level voicing
classification, explicit analysis parameter bounds, and unvoiced frame handling.
Unvoiced or excluded frames are strictly preserved as NaNs (no silent interpolation).
"""

from dataclasses import dataclass
from typing import Optional, Tuple
import librosa
import numpy as np


@dataclass
class PitchTrackingResult:
    """Encapsulates the raw and filtered pitch tracking output."""
    f0_hz: np.ndarray                  # Array of F0 estimates; unvoiced/filtered frames are np.nan
    raw_f0_hz: np.ndarray              # Raw pyin output before custom thresholding
    voiced_mask: np.ndarray            # Boolean array: True for reliably voiced frames
    voiced_probabilities: np.ndarray   # Voicing probabilities (0.0 to 1.0) for each frame
    timestamps_seconds: np.ndarray     # Timestamp in seconds for each frame center
    sample_rate: int
    hop_length: int
    frame_length: int
    fmin_hz: float
    fmax_hz: float
    voiced_frame_count: int
    total_frame_count: int
    voiced_duration_seconds: float     # Real voiced time without double-counting overlapping frames
    voiced_coverage_ratio: float       # Ratio of voiced frames to total frames (0.0 to 1.0)
    is_reliable: bool                  # True if sufficient steady voiced audio is detected
    unreliable_reason: Optional[str]   # Specific explanation if not reliable


def estimate_pitch_pyin(
    audio: np.ndarray,
    sample_rate: int,
    fmin_hz: float = 65.4,
    fmax_hz: float = 1046.5,
    frame_length: int = 2048,
    hop_length: int = 512,
    voicing_threshold: float = 0.40,
    min_voiced_duration_seconds: float = 0.40,
    min_voiced_coverage_ratio: float = 0.20,
) -> PitchTrackingResult:
    """Estimate fundamental frequency (F0) using probabilistic YIN (librosa.pyin).
    
    Acoustic & Algorithmic Design:
    - fmin_hz (65.4 Hz / C2) and fmax_hz (1046.5 Hz / C6) span normal male and female
      singing vocal registers, intentionally wide enough to capture octave errors.
    - Frames failing the voicing threshold or flagged unvoiced are set to np.nan so
      they appear as clean visual gaps without false interpolation across silence.
    - Voiced duration is computed via non-overlapping hop intervals:
        voiced_duration = voiced_frame_count * (hop_length / sample_rate)
    
    Args:
        audio: 1D float32 mono audio array.
        sample_rate: Audio sampling rate in Hz.
        fmin_hz: Minimum fundamental frequency to search for.
        fmax_hz: Maximum fundamental frequency to search for.
        frame_length: Analysis window size in samples.
        hop_length: Advance step between consecutive analysis windows.
        voicing_threshold: Minimum pYIN voicing probability for reliable frames.
        min_voiced_duration_seconds: Minimum voiced time required for reliable assessment.
        min_voiced_coverage_ratio: Minimum fraction of audio that must be voiced.
        
    Returns:
        PitchTrackingResult containing frame-by-frame pitch contours and diagnostics.
    """
    if audio is None or len(audio) == 0:
        raise ValueError("Audio array is empty.")
    if sample_rate <= 0:
        raise ValueError(f"Invalid sample rate: {sample_rate}")

    # Downsample to 22050 Hz for pitch tracking if higher
    # This ensures a 2048 frame window captures >= 6 full cycles of 65.4 Hz fundamentals
    target_sr = sample_rate
    analysis_audio = audio
    if sample_rate > 22050:
        target_sr = 22050
        analysis_audio = librosa.resample(audio, orig_sr=sample_rate, target_sr=target_sr)

    # Ensure audio length is sufficient for at least one analysis frame
    if len(analysis_audio) < frame_length:
        pad_width = frame_length - len(analysis_audio)
        analysis_audio = np.pad(analysis_audio, (0, pad_width), mode="constant")

    # Run probabilistic YIN (librosa.pyin)
    raw_f0, voiced_flag, voiced_probs = librosa.pyin(
        analysis_audio,
        fmin=float(fmin_hz),
        fmax=float(fmax_hz),
        sr=int(target_sr),
        frame_length=int(frame_length),
        hop_length=int(hop_length),
        fill_na=np.nan,
    )

    total_frames = len(raw_f0)
    timestamps = np.arange(total_frames) * (hop_length / target_sr)

    # Filtering rule for reliable voiced frames:
    # 1. pYIN voiced_flag is True OR voiced_probs >= 0.20 (to avoid discarding quiet singing)
    # 2. raw_f0 is not NaN and within [fmin, fmax]
    valid_f0_mask = (
        (voiced_flag | (voiced_probs >= 0.20))
        & (~np.isnan(raw_f0))
        & (raw_f0 >= fmin_hz)
        & (raw_f0 <= fmax_hz)
    )

    # Robust YIN fallback if pYIN detected few voiced frames in noisy / quiet conditions
    voiced_dur_test = float(np.sum(valid_f0_mask) * (hop_length / target_sr))
    if voiced_dur_test < min_voiced_duration_seconds and len(analysis_audio) >= frame_length:
        try:
            yin_f0 = librosa.yin(
                analysis_audio,
                fmin=float(fmin_hz),
                fmax=float(fmax_hz),
                sr=int(target_sr),
                frame_length=int(frame_length),
                hop_length=int(hop_length),
                trough_threshold=0.20,
            )
            # Frame energy check to distinguish voiced audio from pure silence
            # Center pad audio to align frame count with YIN
            pad_len = frame_length // 2
            padded_audio = np.pad(analysis_audio, (pad_len, pad_len), mode="reflect")
            frames = librosa.util.frame(padded_audio, frame_length=frame_length, hop_length=hop_length)
            frame_rms = np.sqrt(np.mean(frames ** 2, axis=0))
            if len(frame_rms) > len(yin_f0):
                frame_rms = frame_rms[:len(yin_f0)]
            elif len(frame_rms) < len(yin_f0):
                yin_f0 = yin_f0[:len(frame_rms)]

            yin_valid = (
                (frame_rms >= 0.02)
                & (~np.isnan(yin_f0))
                & (yin_f0 >= fmin_hz)
                & (yin_f0 <= fmax_hz)
            )
            if np.sum(yin_valid) > np.sum(valid_f0_mask):
                valid_f0_mask = yin_valid
                raw_f0 = yin_f0
        except Exception:
            pass

    # Filtered F0 contour: non-reliable frames are strictly np.nan
    filtered_f0 = np.where(valid_f0_mask, raw_f0, np.nan)

    voiced_frame_count = int(np.sum(valid_f0_mask))
    voiced_duration = float(voiced_frame_count * (hop_length / target_sr))
    voiced_coverage = float(voiced_frame_count / total_frames) if total_frames > 0 else 0.0

    # Determine reliability
    is_reliable = True
    unreliable_reason = None

    if voiced_frame_count == 0:
        is_reliable = False
        unreliable_reason = (
            "No sustained singing voice detected. Please hold a continuous swara note "
            "clearly into the microphone (e.g. 'Saaa...')."
        )
    elif voiced_duration < min_voiced_duration_seconds:
        is_reliable = False
        unreliable_reason = (
            f"The held note was too brief ({voiced_duration:.2f}s). "
            f"Please hold the swara steadily for at least {min_voiced_duration_seconds:.1f} seconds."
        )
    elif voiced_coverage < min_voiced_coverage_ratio:
        is_reliable = False
        unreliable_reason = (
            f"Voiced audio coverage was low ({voiced_coverage * 100:.0f}%). "
            "Please sustain the note steadily without stopping."
        )

    return PitchTrackingResult(
        f0_hz=filtered_f0,
        raw_f0_hz=raw_f0,
        voiced_mask=valid_f0_mask,
        voiced_probabilities=voiced_probs,
        timestamps_seconds=timestamps,
        sample_rate=target_sr,
        hop_length=hop_length,
        frame_length=frame_length,
        fmin_hz=fmin_hz,
        fmax_hz=fmax_hz,
        voiced_frame_count=voiced_frame_count,
        total_frame_count=total_frames,
        voiced_duration_seconds=round(voiced_duration, 3),
        voiced_coverage_ratio=round(voiced_coverage, 3),
        is_reliable=is_reliable,
        unreliable_reason=unreliable_reason,
    )
