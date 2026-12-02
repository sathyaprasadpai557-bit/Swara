"""Structured Carnatic Music Lessons Library for SwaraSadhana.

Covers Sarali Varisai, Jantai Varisai, Alankaram, Varnams, Kritis, and Raga Lessons
with Shruti-aligned synthesized audio examples and persistent progress tracking.
"""

import html
from typing import Any, Dict
import streamlit as st

from curriculum_data import LESSONS_CATALOG, synthesize_swara_sequence_wav
from database import get_user_lesson_progress, mark_lesson_status, remove_lesson_completion
from reference_mapping import CARNATIC_KATTAI_MAP
from theme import render_page_header


def render_lessons_page(user: Dict[str, Any]) -> None:
    """Render the interactive Carnatic Music Lessons Library."""
    render_page_header(
        title="Carnatic Lessons Library",
        subtitle="Structured Sarali Varisai, Jantai Varisai, Alankaram, Varnams, Kritis, and Raga lessons.",
        icon_key="lessons",
        badge="Curriculum",
    )

    user_id = user["id"]
    lesson_progress = get_user_lesson_progress(user_id)

    total_lessons = len(LESSONS_CATALOG)
    completed_count = sum(
        1 for l in LESSONS_CATALOG if lesson_progress.get(l["id"], {}).get("status") == "completed"
    )
    pct = round((completed_count / total_lessons) * 100.0, 0) if total_lessons else 0.0

    # Progress Overview Bar
    st.markdown(
        f"""
        <div style="background: #19132D; border: 1px solid #3E2F5E; border-radius: 14px; padding: 16px 20px; margin-bottom: 18px;">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
                <span style="font-weight:700;color:#F7F1E8;font-size:1.0rem;">Curriculum Progress</span>
                <span style="color:#E9B44C;font-weight:700;font-size:0.92rem;">{completed_count} / {total_lessons} Lessons Completed ({int(pct)}%)</span>
            </div>
            <div style="width:100%;height:9px;background:#100B20;border-radius:999px;overflow:hidden;border:1px solid #3E2F5E;">
                <div style="width:{pct}%;height:100%;background:linear-gradient(90deg,#E9B44C,#FFB547);border-radius:999px;"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Category & Shruti Controls
    col_c1, col_c2 = st.columns([1.4, 1.0])
    with col_c1:
        categories = [
            "All Lessons",
            "Sarali Varisai",
            "Jantai Varisai",
            "Alankaram",
            "Varnams",
            "Kritis",
            "Raga Lessons",
        ]
        selected_cat = st.selectbox("Lesson Category", options=categories, index=0, key="lessons_cat_filter")

    with col_c2:
        kattai_keys = list(CARNATIC_KATTAI_MAP.keys())
        default_shruti = user.get("preferred_shruti", "1 Kattai (C)")
        idx = kattai_keys.index(default_shruti) if default_shruti in kattai_keys else 0
        chosen_shruti = st.selectbox("Audio Example Shruti", options=kattai_keys, index=idx, key="lessons_shruti_sel")
        tonic_hz = CARNATIC_KATTAI_MAP[chosen_shruti]["frequency_hz"]

    filtered = [
        l for l in LESSONS_CATALOG
        if selected_cat == "All Lessons" or l["category"] == selected_cat
    ]

    for lesson in filtered:
        lid = lesson["id"]
        is_done = lesson_progress.get(lid, {}).get("status") == "completed"
        status_pill = (
            '<span style="background:#192E2B;color:#4ADE80;border:1px solid #4ADE80;font-size:0.75rem;font-weight:700;padding:3px 10px;border-radius:999px;">Completed</span>'
            if is_done
            else '<span style="background:#19132D;color:#B8AECF;border:1px solid #3E2F5E;font-size:0.75rem;font-weight:700;padding:3px 10px;border-radius:999px;">Ready to Practice</span>'
        )

        st.markdown(
            f"""
            <div style="background: #241A3B; border: 1px solid {'rgba(74,222,128,0.45)' if is_done else '#3E2F5E'};
                        border-radius: 16px; padding: 18px 20px; margin-bottom: 10px;">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px;margin-bottom:6px;">
                    <div>
                        <span style="color:#E9B44C;font-size:0.76rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;">
                            {html.escape(lesson['category'])} • {html.escape(lesson['level'])} • {html.escape(lesson['raga'])}
                        </span>
                        <h3 style="margin:4px 0 2px 0;font-size:1.18rem;color:#F7F1E8;">{html.escape(lesson['title'])}</h3>
                    </div>
                    {status_pill}
                </div>
                <p style="color:#B8AECF;font-size:0.90rem;margin:0 0 10px 0;">{html.escape(lesson['description'])}</p>
                <div style="background:#100B20;border:1px solid #3E2F5E;border-radius:10px;padding:10px 14px;font-family:monospace;font-size:0.92rem;color:#FFB547;">
                    {html.escape(lesson['notation'])}
                </div>
                <div style="font-size:0.78rem;color:#B8AECF;margin-top:6px;">Tala: <strong style="color:#F7F1E8;">{html.escape(lesson['tala'])}</strong></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        b1, b2, b3 = st.columns([1.2, 1.2, 1.0])
        with b1:
            if st.button("Listen Audio Example", key=f"lesson_play_{lid}", use_container_width=True):
                st.session_state[f"lesson_audio_open_{lid}"] = True
        with b2:
            if st.button(f"Practice in Studio →", key=f"lesson_prac_{lid}", type="primary", use_container_width=True):
                st.session_state["practice_selected_raga"] = lesson["raga"]
                st.session_state["practice_target_swara"] = lesson["practice_swara"]
                st.session_state["practice_recommended_exercise"] = f"{lesson['title']}: {lesson['notation']}"
                st.session_state["current_page"] = "practice"
                st.rerun()
        with b3:
            if st.button("Mark Done" if not is_done else "Undo Done", key=f"lesson_done_{lid}", use_container_width=True):
                if is_done:
                    remove_lesson_completion(user_id, lid)
                else:
                    mark_lesson_status(user_id, lid, status="completed", best_accuracy=100.0)
                st.rerun()

        if st.session_state.get(f"lesson_audio_open_{lid}", False):
            wav_bytes = synthesize_swara_sequence_wav(lesson["tokens"], tonic_hz=tonic_hz, note_duration=0.52)
            st.audio(wav_bytes, format="audio/wav")

        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
