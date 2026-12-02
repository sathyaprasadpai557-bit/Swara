"""Evaluation module for Carnatic Shruti Practice.

Implements the initial, unvalidated engineering practice-scoring formula:
    E = mean absolute cents error across eligible voiced frames in the sustained segment
    C = configurable full-penalty error in cents (default C = 100 cents)
    pitch_score = 100 * max(0, 1 - E / C)

Evaluates pitch deviation, stability, and constructive plain-language feedback.
Does NOT compute duration accuracy or proficiency-dependent composite scores.
"""

from dataclasses import dataclass
from typing import Optional
import numpy as np

from input_validation import ContinuousSegment, ValidationReport
from pitch_estimation import PitchTrackingResult
from reference_mapping import detect_closest_swara_and_note


@dataclass
class SwaraEvaluationReport:
    """Encapsulates the acoustic analysis and intonation feedback for a practice attempt."""
    target_swara_label: str
    target_hz: float
    tonic_hz: float
    is_valid_attempt: bool
    user_alert_message: Optional[str]
    evidence_reason: Optional[str]
    
    # Popup & Summary Fields
    detected_swara: str                          # Closest detected swara (e.g. 'Sa')
    detected_western_note: str                   # Closest Western note (e.g. 'C4')
    pitch_accuracy_percent: Optional[float]      # Practice score (0 - 100) combining deviation & stability
    pitch_difference_cents: Optional[float]      # Signed pitch difference from target (e.g. -1.3 cents)
    simple_result: str                           # 'Excellent', 'Good', 'Needs Improvement', or 'Unable to Analyse'
    simple_stability: str                        # 'Excellent', 'Good', or 'Needs Improvement'
    
    # Detailed Metrics
    mean_absolute_cents: Optional[float]         # Mean absolute error E
    representative_cents: Optional[float]        # Median signed cents deviation
    representative_hz: Optional[float]           # Median detected F0 in Hz
    cents_stability_std: Optional[float]         # Standard deviation of cents across voiced frames
    pitch_direction: Optional[str]               # 'In Tune', 'Sharp (Above Target)', or 'Flat (Below Target)'
    stability_description: Optional[str]         # Descriptive label based on documented std-dev thresholds
    
    # Recording & Segment Diagnostics
    voiced_duration_seconds: float
    evaluated_segment_duration: float
    voiced_coverage_percent: float
    
    # Pitch contour arrays for interactive Plotly graph
    timestamps_seconds: np.ndarray
    cents_contour: np.ndarray                    # Frame-by-frame cents deviations (NaN for unvoiced gaps)
    
    # Constructive feedback
    feedback_message: str
    detection_confidence_percent: Optional[float] = None  # Confidence when no target swara is pre-selected


def evaluate_swara_attempt(
    tracking_result: PitchTrackingResult,
    validation_report: ValidationReport,
    target_hz: Optional[float],
    tonic_hz: float,
    target_swara_label: Optional[str] = "Sa (Shadjam)",
    full_penalty_cents: float = 100.0,
) -> SwaraEvaluationReport:
    """Evaluate pitch accuracy and stability against target frequency or free singing mode.
    
    Modes:
    1. Target Swara Mode (target_hz > 0):
       Evaluates intonation accuracy against the specific target:
       accuracy_score = 100 - (E * 0.8) - (sigma * 0.2)
    2. Free Practice Mode (target_hz is None or <= 0):
       Identifies the sung swara/note, displays pitch stability and
       note-detection confidence without claiming arbitrary target-note accuracy.
    """
    is_free_practice = target_hz is None or target_hz <= 0 or target_swara_label in ("Free Practice (Auto-Detect Note)", "Free Practice", None)

    # If input validation failed or attempt was not a valid sustained note
    if not validation_report.is_valid_attempt or validation_report.candidate_segment is None:
        user_msg = "Unable to analyse this audio. Please record a clear, steady swara."
        evidence = validation_report.evidence_reason or validation_report.user_message
        return SwaraEvaluationReport(
            target_swara_label=target_swara_label or "Free Practice",
            target_hz=target_hz or 0.0,
            tonic_hz=tonic_hz,
            is_valid_attempt=False,
            user_alert_message=user_msg,
            evidence_reason=evidence,
            detected_swara="Unknown",
            detected_western_note="N/A",
            pitch_accuracy_percent=None,
            pitch_difference_cents=None,
            simple_result="Unable to Analyse",
            simple_stability="N/A",
            detection_confidence_percent=None,
            mean_absolute_cents=None,
            representative_cents=None,
            representative_hz=None,
            cents_stability_std=None,
            pitch_direction=None,
            stability_description=None,
            voiced_duration_seconds=validation_report.total_voiced_duration,
            evaluated_segment_duration=validation_report.longest_segment_duration,
            voiced_coverage_percent=round(validation_report.voiced_coverage_ratio * 100, 1),
            timestamps_seconds=tracking_result.timestamps_seconds,
            cents_contour=np.full_like(tracking_result.f0_hz, np.nan),
            feedback_message="Unable to analyse this audio. Please record a clear, steady swara.",
        )

    # Valid attempt: compute sustained segment diagnostics
    seg = validation_report.candidate_segment
    seg_f0 = seg.f0_values
    rep_hz = float(np.median(seg_f0))
    detected_swara, detected_note, cents_offset = detect_closest_swara_and_note(rep_hz, tonic_hz)

    # Determine reference pitch
    if is_free_practice:
        # Expected exact pitch of the detected swarasthana relative to tonic
        effective_target_hz = float(rep_hz / (2.0 ** (cents_offset / 1200.0)))
        effective_label = f"Auto-Detected: {detected_swara}"
    else:
        effective_target_hz = float(target_hz)
        effective_label = str(target_swara_label)

    # Compute cents contour relative to effective target pitch
    valid_mask = tracking_result.voiced_mask
    valid_f0 = tracking_result.f0_hz[valid_mask]
    cents_contour = np.full_like(tracking_result.f0_hz, np.nan, dtype=float)
    cents_contour[valid_mask] = 1200.0 * np.log2(valid_f0 / effective_target_hz)

    # Evaluate sustained segment frames
    seg_cents = 1200.0 * np.log2(seg_f0 / effective_target_hz)
    mean_abs_cents = float(np.mean(np.abs(seg_cents)))
    rep_cents = float(np.median(seg_cents))
    cents_std = float(np.std(seg_cents, ddof=1)) if len(seg_cents) > 1 else 0.0

    # Categorize stability
    if cents_std <= 8.0:
        simple_stability = "Excellent"
        stability_desc = "Excellent Stability (±8c or less)"
    elif cents_std <= 20.0:
        simple_stability = "Good"
        stability_desc = "Good Stability (±8c to ±20c)"
    else:
        simple_stability = "Needs Improvement"
        stability_desc = "Needs Improvement (> ±20c)"

    # Categorize direction
    if abs(rep_cents) <= 10.0:
        direction = "In Tune (On Target)"
    elif rep_cents > 10.0:
        direction = "Sharp (Above Target)"
    else:
        direction = "Flat (Below Target)"

    # Outcome handling: Free Practice vs Target Swara Evaluation
    if is_free_practice:
        detection_confidence = round(float(max(0.0, min(100.0, 100.0 - (cents_std * 2.0)))), 1)
        accuracy_score = None
        simple_result = f"Detected {detected_swara}"
        feedback_text = (
            f"Free Practice: Detected sustained note {detected_swara} ({detected_note}) at {rep_hz:.1f} Hz. "
            f"Vocal stability is {simple_stability.lower()} (±{cents_std:.1f} cents) with {detection_confidence}% detection confidence."
        )
    else:
        combined_penalty = (mean_abs_cents * 0.8) + (cents_std * 0.2)
        accuracy_score = round(float(max(0.0, min(100.0, 100.0 - combined_penalty))), 1)
        detection_confidence = 100.0

        if accuracy_score >= 90.0:
            simple_result = "Excellent"
        elif accuracy_score >= 75.0:
            simple_result = "Good"
        else:
            simple_result = "Needs Improvement"

        feedback_parts = []
        if rep_cents >= 1050.0 and rep_cents <= 1350.0:
            feedback_parts.append(
                "Note detected one octave higher (Tara Sthayi, ~+1200 cents). "
                "You are singing in the upper octave relative to the middle register target."
            )
        elif rep_cents <= -1050.0 and rep_cents >= -1350.0:
            feedback_parts.append(
                "Note detected one octave lower (Mandra Sthayi, ~-1200 cents). "
                "You are singing in the lower octave relative to the middle register target."
            )
        elif abs(rep_cents) <= 10.0:
            feedback_parts.append(
                f"Accurate intonation! Your pitch center is within {abs(rep_cents):.1f} cents of the target shruti."
            )
        elif rep_cents > 10.0:
            feedback_parts.append(
                f"Your pitch is sharp by +{rep_cents:.1f} cents. "
                "Relax your throat tension to bring the pitch down to the drone."
            )
        else:
            feedback_parts.append(
                f"Your pitch is flat by {rep_cents:.1f} cents. "
                "Engage diaphragm breath support to lift the note onto the drone."
            )

        if cents_std <= 8.0:
            feedback_parts.append("Your sustained control is very steady.")
        elif cents_std <= 20.0:
            feedback_parts.append("Good sustained tone with moderate natural vibrato.")
        else:
            feedback_parts.append(
                f"Pitch wavered by ±{cents_std:.1f} cents. Focus on holding a calm, steady vowel."
            )
        feedback_text = " ".join(feedback_parts)

    return SwaraEvaluationReport(
        target_swara_label=effective_label,
        target_hz=round(effective_target_hz, 2),
        tonic_hz=tonic_hz,
        is_valid_attempt=True,
        user_alert_message=None,
        evidence_reason=validation_report.evidence_reason,
        detected_swara=detected_swara,
        detected_western_note=detected_note,
        pitch_accuracy_percent=accuracy_score,
        pitch_difference_cents=round(rep_cents, 1),
        simple_result=simple_result,
        simple_stability=simple_stability,
        detection_confidence_percent=detection_confidence,
        mean_absolute_cents=round(mean_abs_cents, 1),
        representative_cents=round(rep_cents, 1),
        representative_hz=round(rep_hz, 1),
        cents_stability_std=round(cents_std, 1),
        pitch_direction=direction,
        stability_description=stability_desc,
        voiced_duration_seconds=round(validation_report.total_voiced_duration, 2),
        evaluated_segment_duration=round(seg.duration_seconds, 2),
        voiced_coverage_percent=round(validation_report.voiced_coverage_ratio * 100, 1),
        timestamps_seconds=tracking_result.timestamps_seconds,
        cents_contour=cents_contour,
        feedback_message=feedback_text,
    )
