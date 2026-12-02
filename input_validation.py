"""Input validation module for Carnatic Shruti Practice.

Distinguishes usable sustained-note practice attempts from silence, background
noise, brief speech, and fragmented ordinary speech.

KEY ACOUSTIC PRINCIPLES:
1. Closeness to target swara is NEVER used to decide if input is singing.
   A sustained wrong note is valid singing and will receive an accurate low score.
2. Combines multiple heuristic features:
   - Total voiced coverage
   - Continuous uninterrupted voiced-segment duration (speech: <0.4s; singing: >=0.5s)
   - Pitch continuity and rate of pitch inflection (semitones/sec)
   - Distribution of voiced vs unvoiced intervals
3. Acknowledged limitation: Acoustically, a sustained spoken vowel (e.g. "aaah")
   is physically similar to a sung note and will be accepted for intonation evaluation.
"""

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Tuple
import numpy as np


class ValidationOutcome(str, Enum):
    VALID_SUSTAINED = "valid_sustained_attempt"
    SILENCE_OR_NO_VOICE = "silence_or_no_usable_voice"
    INSUFFICIENT_AUDIO = "insufficient_audio"
    UNSUITABLE_OR_SPEECH = "unsuitable_or_likely_speech"
    UNCERTAIN = "uncertain"
    DECODING_ERROR = "decoding_error"


@dataclass
class ContinuousSegment:
    """Represents a continuous voiced time segment."""
    start_frame: int
    end_frame: int
    frame_count: int
    duration_seconds: float
    f0_values: np.ndarray
    mean_f0_hz: float
    std_f0_hz: float
    semitone_spread: float
    max_pitch_jump_rate: float


@dataclass
class ValidationReport:
    """Comprehensive diagnostic result from the input validation check."""
    outcome: ValidationOutcome
    is_valid_attempt: bool
    user_message: str
    evidence_reason: str
    
    # Heuristic feature measurements
    total_audio_duration: float
    total_voiced_duration: float
    voiced_coverage_ratio: float
    longest_segment_duration: float
    candidate_segment: Optional[ContinuousSegment] = None


def extract_continuous_segments(
    voiced_mask: np.ndarray,
    f0_hz: np.ndarray,
    hop_length: int,
    sample_rate: int,
    max_gap_frames: int = 1,
) -> List[ContinuousSegment]:
    """Identify contiguous voiced segments, allowing up to max_gap_frames micro-dips."""
    segments: List[ContinuousSegment] = []
    total_frames = len(voiced_mask)
    if total_frames == 0 or not np.any(voiced_mask):
        return segments

    frame_dur = hop_length / sample_rate
    in_segment = False
    start_idx = 0
    current_gap = 0
    segment_frame_indices: List[int] = []

    for i in range(total_frames):
        is_voiced = voiced_mask[i] and not np.isnan(f0_hz[i]) and f0_hz[i] > 0
        
        if is_voiced:
            if not in_segment:
                in_segment = True
                start_idx = i
                segment_frame_indices = [i]
                current_gap = 0
            else:
                segment_frame_indices.append(i)
                current_gap = 0
        else:
            if in_segment:
                current_gap += 1
                if current_gap > max_gap_frames:
                    # Finalize current segment
                    end_idx = i - current_gap
                    seg_f0 = f0_hz[segment_frame_indices]
                    seg_f0_clean = seg_f0[~np.isnan(seg_f0)]
                    
                    if len(seg_f0_clean) >= 2:
                        duration = len(segment_frame_indices) * frame_dur
                        mean_f0 = float(np.mean(seg_f0_clean))
                        std_f0 = float(np.std(seg_f0_clean))
                        
                        # Semitone spread
                        min_f0 = np.min(seg_f0_clean)
                        max_f0 = np.max(seg_f0_clean)
                        semi_spread = float(12.0 * np.log2(max_f0 / min_f0)) if min_f0 > 0 else 0.0
                        
                        # Frame-to-frame jump rate (semitones per second)
                        log_diffs = np.abs(np.diff(np.log2(seg_f0_clean)))
                        jump_rates = (12.0 * log_diffs) / frame_dur
                        max_jump_rate = float(np.max(jump_rates)) if len(jump_rates) > 0 else 0.0
                        
                        segments.append(
                            ContinuousSegment(
                                start_frame=start_idx,
                                end_frame=end_idx,
                                frame_count=len(segment_frame_indices),
                                duration_seconds=round(duration, 3),
                                f0_values=seg_f0_clean,
                                mean_f0_hz=round(mean_f0, 2),
                                std_f0_hz=round(std_f0, 2),
                                semitone_spread=round(semi_spread, 2),
                                max_pitch_jump_rate=round(max_jump_rate, 2),
                            )
                        )
                    in_segment = False
                    segment_frame_indices = []
                    current_gap = 0

    # Catch tail segment
    if in_segment and len(segment_frame_indices) >= 2:
        end_idx = total_frames - 1
        seg_f0 = f0_hz[segment_frame_indices]
        seg_f0_clean = seg_f0[~np.isnan(seg_f0)]
        if len(seg_f0_clean) >= 2:
            duration = len(segment_frame_indices) * frame_dur
            mean_f0 = float(np.mean(seg_f0_clean))
            std_f0 = float(np.std(seg_f0_clean))
            min_f0 = np.min(seg_f0_clean)
            max_f0 = np.max(seg_f0_clean)
            semi_spread = float(12.0 * np.log2(max_f0 / min_f0)) if min_f0 > 0 else 0.0
            log_diffs = np.abs(np.diff(np.log2(seg_f0_clean)))
            jump_rates = (12.0 * log_diffs) / frame_dur
            max_jump_rate = float(np.max(jump_rates)) if len(jump_rates) > 0 else 0.0
            
            segments.append(
                ContinuousSegment(
                    start_frame=start_idx,
                    end_frame=end_idx,
                    frame_count=len(segment_frame_indices),
                    duration_seconds=round(duration, 3),
                    f0_values=seg_f0_clean,
                    mean_f0_hz=round(mean_f0, 2),
                    std_f0_hz=round(std_f0, 2),
                    semitone_spread=round(semi_spread, 2),
                    max_pitch_jump_rate=round(max_jump_rate, 2),
                )
            )

    return segments


def validate_practice_attempt(
    audio_mono: np.ndarray,
    sample_rate: int,
    voiced_mask: np.ndarray,
    f0_hz: np.ndarray,
    hop_length: int = 512,
    min_sustained_seconds: float = 0.50,
    min_total_voiced_seconds: float = 0.40,
    min_voiced_coverage_ratio: float = 0.18,
    silence_rms_threshold_db: float = -40.0,
    max_pitch_jump_rate_st_per_sec: float = 30.0,
) -> ValidationReport:
    """Validate whether an audio attempt contains a suitable sustained vocal note.
    
    Returns a ValidationReport with the outcome and evidence-based user message.
    """
    total_samples = len(audio_mono)
    total_duration = total_samples / sample_rate if sample_rate > 0 else 0.0

    # 1. Check for empty or too-short recording
    if total_samples == 0 or total_duration < 0.30:
        return ValidationReport(
            outcome=ValidationOutcome.INSUFFICIENT_AUDIO,
            is_valid_attempt=False,
            user_message="Recording is too brief. Please sustain one swara and record again.",
            evidence_reason=f"Audio signal length ({total_duration:.2f}s) is below 0.3s minimum.",
            total_audio_duration=round(total_duration, 2),
            total_voiced_duration=0.0,
            voiced_coverage_ratio=0.0,
            longest_segment_duration=0.0,
        )

    # 2. Check for silence via RMS or zero signal (avoid overly strict peak threshold so quiet voices pass)
    rms = float(np.sqrt(np.mean(audio_mono ** 2))) if total_samples > 0 else 0.0
    rms_db = float(20.0 * np.log10(rms)) if rms > 1e-9 else -120.0
    peak_val = float(np.max(np.abs(audio_mono))) if total_samples > 0 else 0.0

    if np.all(audio_mono == 0) or rms_db < silence_rms_threshold_db or peak_val < 0.001:
        return ValidationReport(
            outcome=ValidationOutcome.SILENCE_OR_NO_VOICE,
            is_valid_attempt=False,
            user_message="No usable voice detected. Please check your microphone and record again.",
            evidence_reason="Audio signal energy is silent or near-zero.",
            total_audio_duration=round(total_duration, 2),
            total_voiced_duration=0.0,
            voiced_coverage_ratio=0.0,
            longest_segment_duration=0.0,
        )

    # 3. Voiced frames coverage
    total_frames = len(voiced_mask)
    voiced_frame_count = int(np.sum(voiced_mask & (~np.isnan(f0_hz))))
    voiced_duration = voiced_frame_count * (hop_length / sample_rate)
    voiced_coverage = voiced_frame_count / total_frames if total_frames > 0 else 0.0

    if voiced_duration < min_total_voiced_seconds or voiced_frame_count == 0:
        return ValidationReport(
            outcome=ValidationOutcome.INSUFFICIENT_AUDIO,
            is_valid_attempt=False,
            user_message="Could not confirm a sustained note. Please hold one steady swara (e.g. 'Saaa...') and record again.",
            evidence_reason="No sustained vocal pitch found. Background sounds or ambient noise were detected instead of singing.",
            total_audio_duration=round(total_duration, 2),
            total_voiced_duration=round(voiced_duration, 2),
            voiced_coverage_ratio=round(voiced_coverage, 2),
            longest_segment_duration=0.0,
        )

    # 4. Continuous Sustained Segment Extraction
    segments = extract_continuous_segments(voiced_mask, f0_hz, hop_length, sample_rate)
    if not segments:
        return ValidationReport(
            outcome=ValidationOutcome.INSUFFICIENT_AUDIO,
            is_valid_attempt=False,
            user_message="Could not confirm a sustained note. Please hold one swara and record again.",
            evidence_reason="No contiguous voiced segments found.",
            total_audio_duration=round(total_duration, 2),
            total_voiced_duration=round(voiced_duration, 2),
            voiced_coverage_ratio=round(voiced_coverage, 2),
            longest_segment_duration=0.0,
        )

    # Sort segments by duration descending
    segments.sort(key=lambda s: s.duration_seconds, reverse=True)
    longest_seg = segments[0]

    # 5. Check if candidate segment meets minimum sustained hold duration
    if longest_seg.duration_seconds < min_sustained_seconds:
        # Multiple fragmented segments of 100-300 ms indicate speech syllables
        return ValidationReport(
            outcome=ValidationOutcome.UNSUITABLE_OR_SPEECH,
            is_valid_attempt=False,
            user_message="Please sing one sustained swara instead of speaking, then try again.",
            evidence_reason=(
                f"Longest continuous voiced segment was only {longest_seg.duration_seconds:.2f}s "
                f"(minimum sustained hold is {min_sustained_seconds:.2f}s). Fragmented voice indicates speech."
            ),
            total_audio_duration=round(total_duration, 2),
            total_voiced_duration=round(voiced_duration, 2),
            voiced_coverage_ratio=round(voiced_coverage, 2),
            longest_segment_duration=longest_seg.duration_seconds,
            candidate_segment=longest_seg,
        )

    # 6. Check pitch continuity inside candidate sustained segment
    # If the candidate segment exhibits extreme inflection (> max_pitch_jump_rate_st_per_sec)
    # and a wide semitone spread (> 8 semitones), it represents dynamic speech prosody
    if (
        longest_seg.max_pitch_jump_rate > max_pitch_jump_rate_st_per_sec
        and longest_seg.semitone_spread > 8.0
    ):
        return ValidationReport(
            outcome=ValidationOutcome.UNSUITABLE_OR_SPEECH,
            is_valid_attempt=False,
            user_message="Please sing one sustained swara instead of speaking, then try again.",
            evidence_reason=(
                f"Pitch contour inside the voiced segment exhibits rapid speech-like pitch jumps "
                f"({longest_seg.max_pitch_jump_rate:.1f} semitones/s) and a wide {longest_seg.semitone_spread:.1f} semitone range."
            ),
            total_audio_duration=round(total_duration, 2),
            total_voiced_duration=round(voiced_duration, 2),
            voiced_coverage_ratio=round(voiced_coverage, 2),
            longest_segment_duration=longest_seg.duration_seconds,
            candidate_segment=longest_seg,
        )

    # 7. Check overall voiced coverage
    if voiced_coverage < min_voiced_coverage_ratio:
        return ValidationReport(
            outcome=ValidationOutcome.UNCERTAIN,
            is_valid_attempt=False,
            user_message="Could not confirm a sustained note. Please hold one swara and record again.",
            evidence_reason=f"Voiced coverage ({voiced_coverage * 100:.0f}%) was too low across the recording.",
            total_audio_duration=round(total_duration, 2),
            total_voiced_duration=round(voiced_duration, 2),
            voiced_coverage_ratio=round(voiced_coverage, 2),
            longest_segment_duration=longest_seg.duration_seconds,
            candidate_segment=longest_seg,
        )

    # 8. Valid Sustained Attempt!
    return ValidationReport(
        outcome=ValidationOutcome.VALID_SUSTAINED,
        is_valid_attempt=True,
        user_message="Valid sustained note confirmed.",
        evidence_reason=(
            f"Detected continuous sustained voiced segment of {longest_seg.duration_seconds:.2f}s "
            f"(mean F0: {longest_seg.mean_f0_hz:.1f} Hz, stability: ±{longest_seg.std_f0_hz:.1f} Hz)."
        ),
        total_audio_duration=round(total_duration, 2),
        total_voiced_duration=round(voiced_duration, 2),
        voiced_coverage_ratio=round(voiced_coverage, 2),
        longest_segment_duration=longest_seg.duration_seconds,
        candidate_segment=longest_seg,
    )
