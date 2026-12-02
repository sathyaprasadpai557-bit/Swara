"""SwaraSadhana - A Shruti-Based Carnatic Swara Pitch Accuracy Platform.

Provides a personalized swara-learning platform with:
- Secure authentication (email/password, salted PBKDF2 hashing)
- Personal dashboard with practice summary, accuracy trends, and recent history
- Swara practice with target tone preview, count-in, live pitch graph, and pYIN pitch evaluation
- Practice history with audio playback and deletion
- Progress tracking with weekly/monthly charts and swara mastery breakdown
"""

import os

# Ensure thread stability for OpenBLAS / SciPy and keep Streamlit on local SQLite
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ.setdefault("SWARASADHANA_FORCE_SQLITE", "1")

import base64
import hashlib
import html
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
import numpy as np
import streamlit as st
import streamlit.components.v1 as components

from audio_processing import AudioMetadata, preprocess_audio, read_audio
from auth_ui import render_auth_page
from dashboard_ui import render_dashboard
from database import (
    get_user_practice_sessions,
    get_user_preferences,
    init_db,
    save_practice_session,
)
from evaluation import SwaraEvaluationReport, evaluate_swara_attempt
from history_ui import render_history_page
from input_validation import ValidationOutcome, validate_practice_attempt
from pitch_estimation import PitchTrackingResult, estimate_pitch_pyin
from progress_ui import render_progress_page
from reference_mapping import (
    CARNATIC_KATTAI_MAP,
    CARNATIC_SWARAS_AND_VARIANTS,
    DEFAULT_OCTAVE_OFFSET,
    SwaraReference,
    calculate_cents_error,
    calculate_target_frequency,
    get_carnatic_swara_grid,
    load_swara_references,
    normalize_shruti_label,
)
from theme import GLOBAL_STUDIO_CSS, render_brand_lockup, render_page_header
from visualization import create_pitch_contour_figure, create_popup_pitch_figure

# -----------------------------------------------------------------------------
# Configuration and Paths
# -----------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
CONFIG_DIR = BASE_DIR / "config"
COMPONENTS_DIR = BASE_DIR / "components" / "mic_recorder"
REFERENCES_CSV = DATA_DIR / "swara_references.csv"
CONFIG_JSON = CONFIG_DIR / "evaluation.json"

# Initialize SQLite database
init_db()

# Declare custom circular microphone component
mic_recorder_component = components.declare_component("mic_recorder", path=str(COMPONENTS_DIR))


@st.cache_data
def get_evaluation_config() -> dict:
    """Load evaluation settings and validation thresholds."""
    if CONFIG_JSON.is_file():
        with open(CONFIG_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


@st.cache_data
def get_swara_references() -> List[SwaraReference]:
    """Load transparent swara reference table from CSV."""
    return load_swara_references(REFERENCES_CSV)


# -----------------------------------------------------------------------------
# Page Configuration & Visual Theme
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="SwaraSadhana | Carnatic Pitch Platform",
    page_icon="🎵",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = GLOBAL_STUDIO_CSS
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# Session State Initialization
# -----------------------------------------------------------------------------
def init_session_state() -> None:
    defaults = {
        "user": None,
        "current_page": "dashboard",
        "last_target_key": None,
        "last_audio_hash": None,
        "current_report": None,
        "current_audio_metadata": None,
        "current_audio_bytes": None,
        "show_accuracy_popup": False,
        "preview_trigger_id": 0,
        "last_saved_session_hash": None,
        "practice_target_swara": "Sa",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


init_session_state()

config = get_evaluation_config()
references = get_swara_references()
scoring_cfg = config.get("scoring", {})
val_cfg = config.get("validation_thresholds", {})
analysis_cfg = config.get("analysis_settings", {})
FULL_PENALTY_CENTS = float(scoring_cfg.get("full_penalty_cents", 100.0))


# -----------------------------------------------------------------------------
# Modal Popup Dialog (@st.dialog)
# -----------------------------------------------------------------------------
@st.dialog("Swara Analysis Result", width="medium")
def show_accuracy_popup(
    report: SwaraEvaluationReport,
    audio_bytes: Optional[bytes],
    user_id: Optional[int] = None,
) -> None:
    """Popup modal displaying accuracy score, pitch metrics, and completed pitch graph."""
    popup_styles = """
<style>
@keyframes popupFadeScale {
    0% { opacity: 0; transform: scale(0.97); }
    100% { opacity: 1; transform: scale(1); }
}
.swara-popup-anim {
    animation: popupFadeScale 0.28s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}
@media (prefers-reduced-motion: reduce) {
    *, ::before, ::after {
        animation-duration: 0.001s !important;
        animation-delay: 0s !important;
        transition-duration: 0.001s !important;
    }
}
</style>
"""
    st.html(popup_styles)

    if not report.is_valid_attempt:
        err_msg = html.escape(str(report.user_alert_message or report.evidence_reason))
        err_html = f"""
<div class="swara-popup-anim" style="background: rgba(127, 29, 29, 0.25); border: 1px solid rgba(239, 68, 68, 0.4); border-left: 4px solid #EF4444; border-radius: 12px; padding: 16px 20px; color: #FCA5A5; margin: 8px 0 16px 0;">
    <div style="font-weight: 800; font-size: 1.05rem; margin-bottom: 4px; color: #F87171;">Unable to analyse this audio. Please record a clear, steady swara.</div>
    <div style="font-size: 0.9rem; color: #FECACA; line-height: 1.45;">{err_msg}</div>
</div>
"""
        st.html(err_html)
    else:
        display_percent = (
            report.pitch_accuracy_percent
            if report.pitch_accuracy_percent is not None
            else (report.detection_confidence_percent if report.detection_confidence_percent is not None else 0.0)
        )
        pct_clamped = max(0.0, min(100.0, float(display_percent)))

        if report.simple_result in ("Excellent", "Good", "Needs Improvement"):
            status_text = report.simple_result
        elif pct_clamped >= 90.0:
            status_text = "Excellent"
        elif pct_clamped >= 75.0:
            status_text = "Good"
        else:
            status_text = "Needs Improvement"

        if status_text == "Excellent":
            badge_bg = "#192E2B"
            badge_color = "#4ADE80"
            badge_border = "#4ADE80"
        elif status_text == "Good":
            badge_bg = "#2E2417"
            badge_color = "#E9B44C"
            badge_border = "#E9B44C"
        else:
            badge_bg = "#261B3E"
            badge_color = "#FFB547"
            badge_border = "#FFB547"

        target_swara_str = html.escape(str(report.target_swara_label or "Sa"))
        target_hz_suffix = f" • {report.target_hz:.1f} Hz" if report.target_hz and report.target_hz > 0 else ""

        ring_deg = round((pct_clamped / 100.0) * 360.0, 1)
        mid_deg = round(ring_deg * 0.55, 1)
        ring_bg = (
            f"conic-gradient(from 0deg, #E9B44C 0deg, #20D9F2 {mid_deg}deg, "
            f"#A66CFF {ring_deg}deg, #241A3B {ring_deg}deg 360deg)"
        )

        det_swara = html.escape(str(report.detected_swara or "Sa"))
        det_note = html.escape(str(report.detected_western_note or "N/A"))
        det_hz_str = f"{report.representative_hz:.1f} Hz" if report.representative_hz else "N/A"
        diff_cents = report.pitch_difference_cents
        diff_str = f"{'+' if (diff_cents or 0.0) > 0 else ''}{diff_cents:.1f} cents" if diff_cents is not None else "N/A"
        stab_str = f"±{report.cents_stability_std:.1f} cents" if report.cents_stability_std is not None else "N/A"
        direction_txt = html.escape(str(report.pitch_direction or "In Tune"))
        summary_msg = html.escape(str(report.feedback_message or ""))

        hero_score_html = f"""
<div class="swara-popup-anim" style="background: #19132D; border: 1px solid #3E2F5E; border-radius: 18px; padding: 22px 16px 20px 16px; display: flex; flex-direction: column; align-items: center; text-align: center; margin-bottom: 16px;">
    <div style="width: 176px; height: 176px; border-radius: 50%; background: {ring_bg}; display: flex; align-items: center; justify-content: center;">
        <div style="width: 150px; height: 150px; border-radius: 50%; background: #100B20; display: flex; flex-direction: column; align-items: center; justify-content: center;">
            <div style="font-size: 2.75rem; font-weight: 800; color: #F7F1E8; line-height: 1.05; letter-spacing: -0.02em; font-family: 'Plus Jakarta Sans', sans-serif;">{pct_clamped:.1f}%</div>
            <div style="font-size: 0.78rem; font-weight: 700; color: #E9B44C; letter-spacing: 0.14em; text-transform: uppercase; margin-top: 6px;">ACCURACY</div>
        </div>
    </div>
    <div style="margin-top: 14px;">
        <span style="display: inline-block; background: {badge_bg}; color: {badge_color}; border: 1.5px solid {badge_border}; font-weight: 700; font-size: 1.0rem; padding: 6px 20px; border-radius: 999px; letter-spacing: 0.02em;">
            {html.escape(status_text)}
        </span>
    </div>
    <div style="margin-top: 12px; font-size: 1.02rem; color: #B8AECF; font-weight: 500;">
        Target Swara: <strong style="color: #F7F1E8; font-weight: 700;">{target_swara_str}</strong><span style="color: #E9B44C; font-weight: 700;">{target_hz_suffix}</span>
    </div>
</div>
<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 14px;">
    <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 12px; padding: 11px 12px; text-align: center;">
        <div style="font-size: 0.72rem; font-weight: 700; color: #E9B44C; text-transform: uppercase; letter-spacing: 0.06em;">Detected</div>
        <div style="font-size: 0.96rem; font-weight: 700; color: #F7F1E8; margin-top: 3px;">{det_swara} ({det_note})</div>
        <div style="font-size: 0.76rem; color: #20D9F2;">{det_hz_str}</div>
    </div>
    <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 12px; padding: 11px 12px; text-align: center;">
        <div style="font-size: 0.72rem; font-weight: 700; color: #E9B44C; text-transform: uppercase; letter-spacing: 0.06em;">Deviation</div>
        <div style="font-size: 0.96rem; font-weight: 700; color: #F7F1E8; margin-top: 3px;">{diff_str}</div>
        <div style="font-size: 0.76rem; color: #B8AECF;">{direction_txt}</div>
    </div>
    <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 12px; padding: 11px 12px; text-align: center;">
        <div style="font-size: 0.72rem; font-weight: 700; color: #E9B44C; text-transform: uppercase; letter-spacing: 0.06em;">Stability</div>
        <div style="font-size: 0.96rem; font-weight: 700; color: #F7F1E8; margin-top: 3px;">{stab_str}</div>
        <div style="font-size: 0.76rem; color: #B8AECF;">{html.escape(str(report.simple_stability or ""))}</div>
    </div>
</div>
"""
        st.html(hero_score_html)
        if summary_msg:
            st.html(
                f'<div style="background: #19132D; border: 1px solid #3E2F5E; border-left: 4px solid #20D9F2; '
                f'border-radius: 10px; padding: 10px 14px; font-size: 0.92rem; color: #F7F1E8; margin-bottom: 14px;">{summary_msg}</div>'
            )

        if report.cents_contour is not None and len(report.cents_contour) > 0 and len(report.timestamps_seconds) > 0:
            post_fig = create_popup_pitch_figure(
                timestamps_seconds=report.timestamps_seconds,
                cents_contour=report.cents_contour,
                target_swara_label=report.target_swara_label,
                target_hz=float(report.target_hz or 0.0),
                tonic_hz=float(report.tonic_hz or 0.0),
            )
            if post_fig is not None:
                st.html("""
<div style="background: #19132D; border: 1px solid #3E2F5E; border-radius: 12px; padding: 10px 14px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin: 6px 0 8px 0;">
    <span style="font-family: 'Playfair Display', Georgia, serif; font-size: 1.12rem; font-weight: 700; color: #F7F1E8;">Pitch Contour</span>
    <div style="display: flex; align-items: center; gap: 16px; font-size: 0.88rem; font-weight: 600;">
        <span style="color: #F7F1E8; display: inline-flex; align-items: center; gap: 6px;">
            <span style="width: 14px; height: 3px; background: #20D9F2; border-radius: 2px; display: inline-block;"></span> Cyan: Your Voice
        </span>
        <span style="color: #F7F1E8; display: inline-flex; align-items: center; gap: 6px;">
            <span style="width: 14px; height: 0; border-top: 2.5px dashed #E9B44C; display: inline-block;"></span> Gold: Target Swara
        </span>
    </div>
</div>
""")
                st.plotly_chart(
                    post_fig,
                    use_container_width=True,
                    key="popup_pitch_contour",
                    config={"displayModeBar": False},
                )

    col_btn1, col_btn2 = st.columns(2)
    with col_btn1:
        if st.button("Practice Again", use_container_width=True, type="primary", key="popup_btn_rec_again"):
            st.session_state["show_accuracy_popup"] = False
            st.session_state["current_report"] = None
            st.session_state["current_audio_bytes"] = None
            st.session_state["current_audio_metadata"] = None
            st.session_state["last_audio_hash"] = None
            st.rerun()
    with col_btn2:
        if st.button("Close", use_container_width=True, key="popup_btn_close"):
            st.session_state["show_accuracy_popup"] = False
            st.rerun()


# -----------------------------------------------------------------------------
# Practice Page Implementation
# -----------------------------------------------------------------------------
def render_practice_page(user: Dict[str, Any]) -> None:
    """Render the vocal Swara Practice interface with live pitch tracking and accuracy analysis."""
    user_id = user["id"]
    user_prefs = get_user_preferences(user_id)

    render_page_header(
        title="Practice",
        subtitle="Select your shruti and target swara, listen to the reference tone, and sing your sustained note.",
        icon_key="practice",
        badge="Live Studio",
    )

    # Row 1: Select Shruti / Tonic, Target Swara, and Swara Variant
    col_shruti, col_swara, col_variant = st.columns([1.05, 1.0, 1.1])

    with col_shruti:
        kattai_labels = list(CARNATIC_KATTAI_MAP.keys())
        default_shruti = normalize_shruti_label(user.get("preferred_shruti", "1 Kattai (C)"))
        shruti_idx = kattai_labels.index(default_shruti) if default_shruti in kattai_labels else 0

        selected_shruti_label = st.selectbox(
            "Select Shruti / Tonic",
            options=kattai_labels,
            index=shruti_idx,
            help="Select your Adhara Shadjam (base tonic shruti) according to Carnatic kattai notation.",
        )
        tonic_hz = CARNATIC_KATTAI_MAP[selected_shruti_label]["frequency_hz"]

    with col_swara:
        FREE_PRACTICE_OPTION = "Free Practice (Auto-Detect Note)"
        swara_options = ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni", FREE_PRACTICE_OPTION]
        rec_swara = st.session_state.get("practice_target_swara", "Sa")
        swara_idx = swara_options.index(rec_swara) if rec_swara in swara_options else 0
        selected_swara = st.selectbox(
            "Target Swara",
            options=swara_options,
            index=swara_idx,
            help="Select the primary Carnatic swara you wish to practice, or choose Free Practice to auto-detect any note.",
        )
        st.session_state["practice_target_swara"] = selected_swara

    with col_variant:
        if selected_swara == FREE_PRACTICE_OPTION:
            selected_variant_name = "Auto-Detect Note"
            selected_variant_ratio = 1.0
            selected_variant_id = "free_practice"
            st.selectbox("Swara Variant", options=["All 12 Swaras (Dynamic)"], disabled=True)
        else:
            variants = CARNATIC_SWARAS_AND_VARIANTS.get(selected_swara, [])
            variant_names = [v["name"] for v in variants]
            def_idx = 0
            if selected_swara == "Ri" and len(variant_names) > 1:
                def_idx = 1
            elif selected_swara == "Ga" and len(variant_names) > 1:
                def_idx = 1
            elif selected_swara == "Dha" and len(variant_names) > 1:
                def_idx = 1
            elif selected_swara == "Ni" and len(variant_names) > 1:
                def_idx = 0

            selected_variant_name = st.selectbox(
                "Swara Variant",
                options=variant_names,
                index=def_idx,
                help="Select the specific Carnatic swara variant.",
            )
            matched_variant = next((v for v in variants if v["name"] == selected_variant_name), variants[0])
            selected_variant_ratio = float(matched_variant["ratio"])
            selected_variant_id = matched_variant["id"]

    # Row 2: Audio Controls (Enable Count-In, Count-In Sound, Preview Target Swara)
    col_opt1, col_opt2, col_opt3 = st.columns([1.1, 1.1, 1.2])

    with col_opt1:
        count_in_enabled = st.checkbox(
            "Enable Count-In",
            value=user_prefs.get("count_in_enabled", True),
            help="Plays reference tone and 3-2-1 visual countdown before recording starts.",
        )

    with col_opt2:
        count_in_sound_enabled = st.checkbox(
            "Count-In Sound",
            value=user_prefs.get("count_in_sound_enabled", True),
            disabled=not count_in_enabled,
            help="Plays audible cue beeps during the count-in.",
        )

    with col_opt3:
        if st.button("🔊 Preview Target Swara", use_container_width=True, help="Listen to the reference target pitch for 2 seconds."):
            st.session_state["preview_trigger_id"] = time.time()

    # Target Frequency Calculation (Madhya Sthayi default register internally)
    selected_octave_offset = DEFAULT_OCTAVE_OFFSET
    is_free_practice = (selected_swara == FREE_PRACTICE_OPTION)

    if is_free_practice:
        target_hz = None
        target_display = "Auto-Detect Note"
        selected_swara_label = FREE_PRACTICE_OPTION
        target_key = f"{tonic_hz}_free_practice_{selected_octave_offset}"
    else:
        target_hz = calculate_target_frequency(
            tonic_hz=tonic_hz,
            ratio_to_tonic=selected_variant_ratio,
            octave_offset=selected_octave_offset,
        )
        target_display = f"{selected_swara} ({selected_variant_name})"
        selected_swara_label = target_display
        target_key = f"{tonic_hz}_{selected_swara}_{selected_variant_id}_{selected_octave_offset}"

    if st.session_state["last_target_key"] != target_key:
        st.session_state["last_target_key"] = target_key
        st.session_state["current_report"] = None
        st.session_state["current_audio_metadata"] = None
        st.session_state["last_audio_hash"] = None
        st.session_state["show_accuracy_popup"] = False

    # Responsive Practice Layout: Left = Recorder & Live Pitch Graph, Right = Target Info & Accuracy Analysis
    col_studio_left, col_studio_right = st.columns([1.35, 1.0], gap="large")

    with col_studio_left:
        swara_grid = get_carnatic_swara_grid(
            tonic_hz=tonic_hz,
            selected_swara=selected_swara,
            selected_variant_name=selected_variant_name,
            target_hz=target_hz,
        )

        rec_result = mic_recorder_component(
            key="circular_mic_recorder",
            target_hz=target_hz or tonic_hz,
            tonic_hz=tonic_hz,
            target_swara=target_display,
            shruti_name=selected_shruti_label,
            count_in_enabled=count_in_enabled,
            count_in_sound_enabled=count_in_sound_enabled,
            is_free_practice=is_free_practice,
            preview_trigger_id=st.session_state.get("preview_trigger_id", 0),
            swara_grid=swara_grid,
        )

        st.markdown('<div class="divider-text">or upload an audio file</div>', unsafe_allow_html=True)

        uploaded_file = st.file_uploader(
            "Upload audio file (WAV or MP3)",
            type=["wav", "mp3"],
            key="upload_input",
            label_visibility="collapsed",
            help="Upload an uncompressed WAV or standard MP3 recording of a sustained note.",
        )

        if uploaded_file is not None:
            st.markdown(
                '<p style="font-size:0.82rem;color:#B8AECF;margin:6px 0 4px 0;font-weight:600;">Uploaded Audio Preview:</p>',
                unsafe_allow_html=True,
            )
            st.audio(uploaded_file)

    # Automatic Processing Pipeline
    raw_audio_bytes: Optional[bytes] = None

    if rec_result and isinstance(rec_result, dict) and "audio_base64" in rec_result and rec_result["audio_base64"]:
        if "pitch_contour_data" in rec_result:
            st.session_state["live_pitch_contour"] = rec_result["pitch_contour_data"]
        try:
            raw_audio_bytes = base64.b64decode(rec_result["audio_base64"])
        except Exception:
            raw_audio_bytes = None
    elif uploaded_file is not None:
        raw_audio_bytes = uploaded_file.getvalue()

    if raw_audio_bytes is not None:
        audio_hash = hashlib.sha256(raw_audio_bytes).hexdigest()

        if st.session_state["last_audio_hash"] != audio_hash:
            with st.spinner("Analysing your swara..."):
                try:
                    mono_audio, audio_meta = read_audio(
                        raw_audio_bytes,
                        silence_threshold_db=val_cfg.get("silence_rms_threshold_db", -45.0),
                        clipping_threshold=analysis_cfg.get("clipping_threshold", 0.999),
                    )

                    proc_audio = preprocess_audio(
                        mono_audio,
                        sample_rate=audio_meta.sample_rate,
                        low_cutoff_hz=50.0,
                        high_cutoff_hz=2200.0,
                        target_peak=0.85,
                    )

                    tracking_res = estimate_pitch_pyin(
                        audio=proc_audio,
                        sample_rate=audio_meta.sample_rate,
                        fmin_hz=analysis_cfg.get("fmin_hz", 65.4),
                        fmax_hz=analysis_cfg.get("fmax_hz", 1046.5),
                        frame_length=analysis_cfg.get("frame_length", 2048),
                        hop_length=analysis_cfg.get("hop_length", 512),
                        voicing_threshold=0.25,
                    )

                    val_report = validate_practice_attempt(
                        audio_mono=proc_audio,
                        sample_rate=audio_meta.sample_rate,
                        voiced_mask=tracking_res.voiced_mask,
                        f0_hz=tracking_res.f0_hz,
                        hop_length=tracking_res.hop_length,
                        min_sustained_seconds=val_cfg.get("min_sustained_segment_seconds", 0.50),
                        min_total_voiced_seconds=val_cfg.get("min_total_voiced_seconds", 0.40),
                        min_voiced_coverage_ratio=val_cfg.get("min_voiced_coverage_ratio", 0.18),
                        silence_rms_threshold_db=val_cfg.get("silence_rms_threshold_db", -45.0),
                        max_pitch_jump_rate_st_per_sec=val_cfg.get("max_pitch_jump_rate_st_per_sec", 30.0),
                    )

                    eval_report = evaluate_swara_attempt(
                        tracking_result=tracking_res,
                        validation_report=val_report,
                        target_hz=target_hz,
                        tonic_hz=tonic_hz,
                        target_swara_label=selected_swara_label,
                        full_penalty_cents=FULL_PENALTY_CENTS,
                    )

                    st.session_state["current_report"] = eval_report
                    st.session_state["current_audio_metadata"] = audio_meta
                    st.session_state["current_audio_bytes"] = raw_audio_bytes
                    st.session_state["last_audio_hash"] = audio_hash

                    if eval_report.is_valid_attempt:
                        if st.session_state.get("last_saved_session_hash") != audio_hash:
                            try:
                                save_practice_session(
                                    user_id=user_id,
                                    target_swara=selected_swara,
                                    swara_variant=selected_variant_name if not is_free_practice else "Auto-Detect",
                                    shruti=selected_shruti_label,
                                    target_hz=target_hz,
                                    detected_hz=eval_report.representative_hz,
                                    accuracy_percent=eval_report.pitch_accuracy_percent or eval_report.detection_confidence_percent or 0.0,
                                    pitch_diff_cents=eval_report.pitch_difference_cents or 0.0,
                                    stability_std=eval_report.cents_stability_std or 0.0,
                                    duration_sec=eval_report.voiced_duration_seconds or 0.0,
                                    result_label=eval_report.simple_result,
                                    feedback_message=eval_report.feedback_message,
                                    audio_bytes=raw_audio_bytes,
                                )
                                st.session_state["last_saved_session_hash"] = audio_hash
                                st.toast("✓ Practice session saved!", icon="🎵")
                            except Exception as save_err:
                                print(f"Error saving practice session: {save_err}")

                    st.session_state["show_accuracy_popup"] = True

                except Exception as exc:
                    st.session_state["current_report"] = SwaraEvaluationReport(
                        target_swara_label=selected_swara_label,
                        target_hz=target_hz or 0.0,
                        tonic_hz=tonic_hz,
                        is_valid_attempt=False,
                        user_alert_message=f"Could not evaluate audio: {exc}",
                        evidence_reason=str(exc),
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
                        voiced_duration_seconds=0.0,
                        evaluated_segment_duration=0.0,
                        voiced_coverage_percent=0.0,
                        timestamps_seconds=np.array([]),
                        cents_contour=np.array([]),
                        feedback_message="Audio decoding or processing error.",
                    )
                    st.session_state["last_audio_hash"] = audio_hash
                    st.session_state["show_accuracy_popup"] = True

    if st.session_state.get("show_accuracy_popup", False) and st.session_state.get("current_report") is not None:
        show_accuracy_popup(
            st.session_state["current_report"],
            st.session_state.get("current_audio_bytes"),
            user_id=user["id"],
        )

    report: Optional[SwaraEvaluationReport] = st.session_state.get("current_report")
    stored_audio: Optional[bytes] = st.session_state.get("current_audio_bytes")

    with col_studio_right:
        target_hz_txt = f"{target_hz:.1f} Hz" if target_hz else f"Auto ({tonic_hz:.1f} Hz tonic)"
        st.markdown(
            f"""
            <div class="ss-card" style="padding:16px 18px;margin-bottom:14px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
                    <span style="font-size:0.74rem;font-weight:800;letter-spacing:0.08em;text-transform:uppercase;color:#E9B44C;">Target Frequency Information</span>
                    <span style="font-size:0.74rem;color:#B8AECF;">{html.escape(selected_shruti_label)}</span>
                </div>
                <div style="font-size:1.08rem;font-weight:700;color:#F7F1E8;">
                    {html.escape(target_display)}
                </div>
                <div style="font-size:0.88rem;color:#20D9F2;font-weight:700;margin-top:4px;">
                    Target Pitch: <span style="color:#FFB547;">{target_hz_txt}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if report is not None:
            if not report.is_valid_attempt:
                st.markdown(
                    f"""
                    <div class="warning-alert" style="margin-bottom:14px;">
                        <strong>{html.escape(report.user_alert_message)}</strong><br>
                        <small style="color:#B8AECF;">{html.escape(report.evidence_reason)}</small>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                direction_txt = report.pitch_direction or "In Tune"
                if "In Tune" in direction_txt:
                    badge_class = "badge-intune"
                elif "Sharp" in direction_txt:
                    badge_class = "badge-sharp"
                else:
                    badge_class = "badge-flat"

                acc_val = (
                    report.pitch_accuracy_percent
                    if report.pitch_accuracy_percent is not None
                    else (report.detection_confidence_percent or 100.0)
                )
                score_head = "Accuracy Analysis" if report.pitch_accuracy_percent is not None else "Detection Confidence"

                st.markdown(
                    f"""
                    <div class="hero-score-box" style="padding:16px 14px;margin-bottom:12px;">
                        <div class="score-label">{score_head} ({html.escape(report.simple_result)})</div>
                        <div class="score-number" style="font-size:2.6rem;">{acc_val:.1f}%</div>
                        <span class="badge-tag {badge_class}">{html.escape(direction_txt)}</span>
                        <div style="font-size:0.84rem;color:#B8AECF;margin-top:8px;">
                            Detected: <strong style="color:#F7F1E8;">{html.escape(report.detected_swara)} ({html.escape(report.detected_western_note)})</strong>
                            at <strong style="color:#20D9F2;">{report.representative_hz:.1f} Hz</strong>
                        </div>
                        <div style="font-size:0.84rem;color:#B8AECF;margin-top:8px;line-height:1.4;">
                            {html.escape(str(report.feedback_message or ""))}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                if st.button("View Result Popup", key="reopen_popup_button", type="primary", use_container_width=True):
                    st.session_state["show_accuracy_popup"] = True
                    st.rerun()

                if stored_audio is not None:
                    st.markdown('<p style="font-size:0.8rem;color:#B8AECF;margin:8px 0 4px 0;font-weight:600;">Recorded Take Playback</p>', unsafe_allow_html=True)
                    st.audio(stored_audio)
        else:
            st.markdown(
                """
                <div class="ss-card-indigo" style="margin-bottom:12px;">
                    <div style="font-size:0.84rem;font-weight:700;color:#E9B44C;margin-bottom:6px;">Ready to Record</div>
                    <p style="font-size:0.86rem;color:#B8AECF;line-height:1.5;margin:0;">
                        Press <strong style="color:#F7F1E8;">Start</strong> on the microphone recorder (or upload a WAV/MP3) to track your live pitch graph and view accuracy results here.
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

        recent_takes = get_user_practice_sessions(user_id, limit=4)
        if recent_takes:
            takes_rows = ""
            for tk in recent_takes:
                tk_swara = html.escape(str(tk.get("target_swara", "Sa")))
                tk_acc = float(tk.get("accuracy_percent", 0.0) or 0.0)
                tk_res = html.escape(str(tk.get("result_label", "Good")))
                takes_rows += (
                    f'<div style="display:flex;justify-content:space-between;align-items:center;'
                    f'padding:7px 0;border-bottom:1px solid rgba(62,47,94,0.65);font-size:0.82rem;">'
                    f'<span style="color:#F7F1E8;font-weight:600;">{tk_swara} <span style="color:#B8AECF;font-weight:400;">• {tk_res}</span></span>'
                    f'<span style="color:#E9B44C;font-weight:700;">{tk_acc:.1f}%</span>'
                    f'</div>'
                )
            st.markdown(
                f"""
                <div class="ss-card" style="padding:14px 16px;">
                    <div style="font-size:0.76rem;font-weight:800;color:#E9B44C;text-transform:uppercase;letter-spacing:0.07em;margin-bottom:6px;">
                        Recent Practice Takes
                    </div>
                    {takes_rows}
                </div>
                """,
                unsafe_allow_html=True,
            )

    if report is not None and report.is_valid_attempt:
        st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)
        col_m1, col_m2, col_m3 = st.columns(3)
        target_str = f"{report.target_hz:.1f} Hz" if report.target_hz > 0 else "Auto-Detected"
        with col_m1:
            cents_sign = "+" if (report.pitch_difference_cents or 0.0) > 0 else ""
            diff_metric = f"{cents_sign}{report.pitch_difference_cents:.1f} cents" if report.pitch_difference_cents is not None else "N/A"
            st.metric(label="Pitch Difference", value=diff_metric, help="Median signed cents deviation from target.")
            st.caption(f"{report.representative_hz:.1f} Hz detected")

        with col_m2:
            st.metric(label="Mean Absolute Error", value=f"{report.mean_absolute_cents:.1f} cents", help="Average absolute cents deviation.")
            st.caption(f"Target: {target_str}")

        with col_m3:
            st.metric(label="Pitch Stability", value=f"±{report.cents_stability_std:.1f} cents", help="Standard deviation across voiced frames.")
            st.caption(f"{report.simple_stability} stability")

        fig = create_pitch_contour_figure(
            timestamps_seconds=report.timestamps_seconds,
            cents_contour=report.cents_contour,
            target_swara_label=report.target_swara_label,
        )
        if fig is not None:
            st.plotly_chart(fig, use_container_width=True)


# -----------------------------------------------------------------------------
# Main Application Controller & Navigation Router
# -----------------------------------------------------------------------------
user = st.session_state.get("user")

if user is None:
    render_auth_page()
else:
    current_page = st.session_state.get("current_page", "dashboard")
    if current_page not in {"dashboard", "practice", "history", "progress"}:
        current_page = "dashboard"
        st.session_state["current_page"] = "dashboard"

    # 1. Desktop Sidebar Navigation
    st.sidebar.markdown(
        f"""
        <div style="padding:8px 4px 16px 4px;border-bottom:1px solid #3E2F5E;margin-bottom:16px;">
            {render_brand_lockup(compact=True)}
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.sidebar.markdown(
        f"""
        <div style="background:#241A3B;border:1px solid #3E2F5E;border-radius:14px;padding:12px 14px;margin-bottom:18px;
                    display:flex;align-items:center;gap:12px;">
            <div style="font-size:1.35rem;background:#19132D;width:42px;height:42px;border-radius:50%;
                        display:flex;align-items:center;justify-content:center;border:1.5px solid #E9B44C;color:#E9B44C;flex-shrink:0;">
                {html.escape(str(user.get('avatar_icon', '♪')))}
            </div>
            <div style="overflow:hidden;">
                <div style="font-weight:700;font-size:0.94rem;color:#F7F1E8;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;">
                    {html.escape(str(user['full_name']))}
                </div>
                <div style="font-size:0.75rem;color:#E9B44C;font-weight:600;">
                    {html.escape(normalize_shruti_label(user.get('preferred_shruti', '1 Kattai (C)')))}
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    nav_items = [
        ("Home", "dashboard"),
        ("Practice", "practice"),
        ("History", "history"),
        ("Progress", "progress"),
    ]

    for label, page_key in nav_items:
        is_active = (current_page == page_key)
        btn_type = "primary" if is_active else "secondary"
        if st.sidebar.button(label, key=f"sidebar_nav_{page_key}", use_container_width=True, type=btn_type):
            st.session_state["current_page"] = page_key
            st.rerun()

    st.sidebar.markdown("<div style='margin-top:24px;border-top:1px solid #3E2F5E;padding-top:14px;'>", unsafe_allow_html=True)
    if st.sidebar.button("Log Out", key="sidebar_logout_btn", use_container_width=True):
        st.session_state["user"] = None
        st.session_state["current_page"] = "login"
        st.rerun()
    st.sidebar.markdown("</div>", unsafe_allow_html=True)

    # 2. View Routing
    if current_page == "dashboard":
        render_dashboard(user)
    elif current_page == "practice":
        render_practice_page(user)
    elif current_page == "history":
        render_history_page(user)
    elif current_page == "progress":
        render_progress_page(user)
    else:
        render_dashboard(user)

    # 3. Mobile Fixed Bottom Navigation Bar (Hidden on desktop via .st-key-mobile_bottom_nav CSS)
    with st.container(key="mobile_bottom_nav"):
        b_c1, b_c2, b_c3, b_c4 = st.columns(4)
        bottom_tabs = [
            (b_c1, "Home", "dashboard"),
            (b_c2, "Practice", "practice"),
            (b_c3, "History", "history"),
            (b_c4, "Progress", "progress"),
        ]
        for col_b, b_lbl, b_key in bottom_tabs:
            with col_b:
                if st.button(
                    b_lbl,
                    key=f"mob_bot_{b_key}",
                    use_container_width=True,
                    type="primary" if current_page == b_key else "secondary",
                ):
                    st.session_state["current_page"] = b_key
                    st.rerun()
