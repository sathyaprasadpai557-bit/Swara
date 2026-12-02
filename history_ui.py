"""Practice History component for SwaraSadhana.

Allows users to filter, inspect, replay, delete, or re-practice their historical
swara practice sessions with strict tenant isolation.
"""

import html
from typing import Any, Dict
import streamlit as st
from database import (
    delete_practice_session,
    get_practice_session_audio,
    get_user_practice_sessions,
)
from reference_mapping import normalize_shruti_label
from theme import render_page_header


def render_history_page(user: Dict[str, Any]) -> None:
    """Render practice history page for authenticated user."""
    user_id = user["id"]

    render_page_header(
        title="Practice History",
        subtitle="Review past vocal takes, listen to recordings, and track pitch accuracy.",
        icon_key="history",
        badge="Archive",
    )

    col_filter1, col_filter2 = st.columns([1.5, 2])
    with col_filter1:
        swara_filter_options = ["All Swaras", "Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"]
        selected_swara_filter = st.selectbox("Filter by Swara", options=swara_filter_options, index=0)

    with col_filter2:
        search_query = st.text_input("Search notes or shruti", placeholder="e.g. C, Panchamam, or Shuddha").strip().lower()

    sessions = get_user_practice_sessions(user_id=user_id, swara_filter=selected_swara_filter)

    if search_query:
        sessions = [
            s for s in sessions
            if search_query in s["target_swara"].lower()
            or search_query in (s["swara_variant"] or "").lower()
            or search_query in s["shruti"].lower()
            or search_query in (s["feedback_message"] or "").lower()
        ]

    st.markdown(
        f"<p style='color: #B8AECF; font-size: 0.88rem; margin: 10px 0 14px 0;'>Showing <strong style='color: #E9B44C;'>{len(sessions)}</strong> practice takes</p>",
        unsafe_allow_html=True,
    )

    if not sessions:
        st.markdown(
            """
            <div style="background: #19132D; border: 1.5px dashed #3E2F5E;
                        border-radius: 16px; padding: 38px 20px; text-align: center; color: #B8AECF; margin-top: 14px;">
                <div style="font-weight: 700; font-size: 1.1rem; color: #F7F1E8; margin-bottom: 6px;">No matching practice sessions found</div>
                <div style="font-size: 0.92rem; max-width: 420px; margin: 0 auto 14px auto; line-height: 1.5;">
                    Try choosing a different swara filter or record a new take in Riyaz Studio.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    for s in sessions:
        sess_id = s["id"]
        swara = html.escape(str(s["target_swara"]))
        variant = html.escape(str(s["swara_variant"] or ""))
        shruti = html.escape(normalize_shruti_label(s["shruti"]))
        target_hz = s["target_hz"]
        detected_hz = float(s["detected_hz"] or 0.0)
        acc = float(s["accuracy_percent"] or 0.0)
        diff = float(s["pitch_diff_cents"] or 0.0)
        stability = float(s["stability_std"] or 0.0)
        duration = float(s["duration_sec"] or 0.0)
        result = html.escape(str(s["result_label"]))
        feedback = html.escape(str(s["feedback_message"] or ""))
        date_str = html.escape(str(s["timestamp"])[:19])
        has_audio = bool(s["has_audio"])

        if acc >= 90.0:
            badge_bg, badge_color, badge_border = "#192E2B", "#4ADE80", "#4ADE80"
        elif acc >= 75.0:
            badge_bg, badge_color, badge_border = "#2E2417", "#E9B44C", "#E9B44C"
        else:
            badge_bg, badge_color, badge_border = "#261B3E", "#A66CFF", "#A66CFF"

        diff_str = f"+{diff:.1f} cents" if diff > 0 else f"{diff:.1f} cents"
        target_hz_str = f"{target_hz:.1f} Hz" if target_hz else "Auto"

        with st.container():
            st.markdown(
                f"""
                <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 16px; padding: 18px 20px; margin-bottom: 12px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; flex-wrap: wrap; gap: 8px;">
                        <div>
                            <span style="font-size: 1.25rem; font-weight: 800; color: #F7F1E8; font-family: 'Playfair Display', Georgia, serif;">{swara}</span>
                            <span style="color: #E9B44C; font-size: 0.92rem; margin-left: 6px;">{variant}</span>
                            <span style="background: #19132D; color: #B8AECF; border: 1px solid #3E2F5E; font-size: 0.78rem; font-weight: 600; padding: 3px 10px; border-radius: 10px; margin-left: 8px;">{shruti}</span>
                        </div>
                        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                            <span style="background: {badge_bg}; color: {badge_color}; border: 1px solid {badge_border}; font-weight: 700; font-size: 0.88rem; padding: 4px 14px; border-radius: 999px;">
                                {acc:.1f}% • {result}
                            </span>
                            <span style="color: #B8AECF; font-size: 0.78rem;">{date_str}</span>
                        </div>
                    </div>
                    <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; background: #19132D; border: 1px solid #3E2F5E; border-radius: 10px; padding: 10px 14px; font-size: 0.85rem;">
                        <div><span style="color: #B8AECF;">Target Freq:</span> <strong style="color: #F7F1E8;">{target_hz_str}</strong></div>
                        <div><span style="color: #B8AECF;">Detected Freq:</span> <strong style="color: #20D9F2;">{detected_hz:.1f} Hz</strong></div>
                        <div><span style="color: #B8AECF;">Deviation:</span> <strong style="color: #E9B44C;">{diff_str}</strong></div>
                        <div><span style="color: #B8AECF;">Stability:</span> <strong style="color: #F7F1E8;">±{stability:.1f}c</strong></div>
                        <div><span style="color: #B8AECF;">Duration:</span> <strong style="color: #F7F1E8;">{duration:.1f}s</strong></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if feedback:
                st.markdown(
                    f'<div style="font-size: 0.88rem; color: #E9B44C; margin: 4px 0 10px 0; font-style: italic;">"{feedback}"</div>',
                    unsafe_allow_html=True,
                )

            col_act1, col_act2 = st.columns([3, 1])
            with col_act1:
                if has_audio:
                    audio_bytes = get_practice_session_audio(sess_id, user_id)
                    if audio_bytes:
                        st.audio(audio_bytes)
                else:
                    st.markdown("<span style='font-size: 0.8rem; color: #B8AECF;'>Audio recording not stored</span>", unsafe_allow_html=True)

            with col_act2:
                if st.button("Delete", key=f"del_sess_{sess_id}", use_container_width=True):
                    if delete_practice_session(sess_id, user_id):
                        st.success("Session deleted.")
                        st.rerun()
