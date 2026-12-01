"""Interactive Raga Journey component for SwaraSadhana.

Provides a structured Beginner -> Intermediate -> Advanced Carnatic learning path
with unlocked/locked status, raga arohanam/avarohanam previews, milestones, and
direct launch into Riyaz Studio.
"""

import html
from typing import Any, Dict
import streamlit as st

from curriculum_data import RAGAS_CATALOG, RAGA_JOURNEY_PATH, synthesize_swara_sequence_wav
from database import (
    get_user_dashboard_stats,
    get_user_lesson_progress,
    mark_lesson_status,
    remove_lesson_completion,
)
from reference_mapping import CARNATIC_KATTAI_MAP
from theme import render_page_header


def render_raga_journey_page(user: Dict[str, Any]) -> None:
    """Render the interactive Raga Journey page."""
    render_page_header(
        title="Raga Journey",
        subtitle="Structured Beginner, Intermediate, and Advanced Carnatic learning paths.",
        icon_key="journey",
        badge="Learning Path",
    )

    user_id = user["id"]
    stats = get_user_dashboard_stats(user_id)
    lesson_progress = get_user_lesson_progress(user_id)
    raga_by_id = {r["id"]: r for r in RAGAS_CATALOG}

    shruti_label = user.get("preferred_shruti", "1 Kattai (C)")
    tonic_hz = CARNATIC_KATTAI_MAP.get(shruti_label, {"frequency_hz": 261.63})["frequency_hz"]

    total_nodes = len(RAGA_JOURNEY_PATH)
    completed_nodes = sum(
        1 for n in RAGA_JOURNEY_PATH if lesson_progress.get(n["node_id"], {}).get("status") == "completed"
    )
    pct_complete = round((completed_nodes / total_nodes) * 100.0, 0) if total_nodes else 0.0

    # Overall Path Progress Banner
    st.markdown(
        f"""
        <div style="background: #19132D; border: 1px solid #3E2F5E; border-radius: 16px;
                    padding: 18px 22px; margin-bottom: 20px;">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:10px;">
                <div>
                    <div style="font-size:0.76rem;color:#E9B44C;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;">Overall Journey Progress</div>
                    <div style="font-size:1.3rem;font-weight:800;color:#F7F1E8;">{completed_nodes} of {total_nodes} Raga Stages Completed ({int(pct_complete)}%)</div>
                </div>
                <div style="font-size:0.86rem;color:#B8AECF;">
                    Sessions: <strong style="color:#F7F1E8;">{stats['total_sessions']}</strong> &nbsp;•&nbsp;
                    Best Accuracy: <strong style="color:#E9B44C;">{stats['best_accuracy']}%</strong>
                </div>
            </div>
            <div style="width:100%;height:10px;background:#100B20;border-radius:999px;overflow:hidden;border:1px solid #3E2F5E;">
                <div style="width:{pct_complete}%;height:100%;background:linear-gradient(90deg,#A66CFF,#E9B44C);border-radius:999px;"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    level_filter = st.selectbox(
        "Filter Path Level",
        options=["All Levels", "Beginner", "Intermediate", "Advanced"],
        index=0,
        key="journey_level_filter",
    )

    nodes = [
        n for n in RAGA_JOURNEY_PATH
        if level_filter == "All Levels" or n["level"] == level_filter
    ]

    for node in nodes:
        node_id = node["node_id"]
        raga = raga_by_id.get(node["raga_id"], RAGAS_CATALOG[0])
        is_completed = lesson_progress.get(node_id, {}).get("status") == "completed"
        is_unlocked = (
            stats["total_sessions"] >= node["unlock_min_sessions"]
            and stats["best_accuracy"] >= node["unlock_min_accuracy"]
        ) or is_completed

        if is_completed:
            status_label = "Completed"
            status_col = "#4ADE80"
            border_col = "rgba(74, 222, 128, 0.5)"
        elif is_unlocked:
            status_label = "Unlocked"
            status_col = "#E9B44C"
            border_col = "rgba(233, 180, 76, 0.45)"
        else:
            status_label = f"Locked (Requires {node['unlock_min_sessions']} takes & {node['unlock_min_accuracy']:.0f}% acc)"
            status_col = "#B8AECF"
            border_col = "#3E2F5E"

        level_col = "#20D9F2" if node["level"] == "Beginner" else ("#A66CFF" if node["level"] == "Intermediate" else "#FFB547")
        arohanam_str = " ".join(raga["arohanam"])
        avarohanam_str = " ".join(raga["avarohanam"])

        st.markdown(
            f"""
            <div style="background: #241A3B; border: 1px solid {border_col}; border-left: 4px solid {status_col};
                        border-radius: 16px; padding: 18px 20px; margin-bottom: 12px;">
                <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px;margin-bottom:8px;">
                    <div>
                        <span style="background:#19132D;color:{level_col};border:1px solid {level_col};font-size:0.74rem;font-weight:700;padding:3px 10px;border-radius:999px;text-transform:uppercase;">
                            Step {node['step']} • {html.escape(node['level'])}
                        </span>
                        <h3 style="margin:8px 0 4px 0;font-size:1.25rem;color:#F7F1E8;">{html.escape(node['title'])}</h3>
                    </div>
                    <span style="background:#19132D;color:{status_col};border:1px solid {status_col};font-size:0.78rem;font-weight:700;padding:4px 12px;border-radius:999px;">
                        {html.escape(status_label)}
                    </span>
                </div>
                <p style="color:#B8AECF;font-size:0.92rem;margin:0 0 10px 0;line-height:1.48;">{html.escape(node['summary'])}</p>
                <div style="background:#19132D;border:1px solid #3E2F5E;border-radius:10px;padding:10px 14px;font-size:0.86rem;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;">
                    <span><strong style="color:#E9B44C;">Arohanam:</strong> <span style="color:#F7F1E8;">{html.escape(arohanam_str)}</span></span>
                    <span><strong style="color:#A66CFF;">Avarohanam:</strong> <span style="color:#F7F1E8;">{html.escape(avarohanam_str)}</span></span>
                    <span><strong style="color:#4ADE80;">Milestone:</strong> <span style="color:#F7F1E8;">{html.escape(node['milestone_reward'])}</span></span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        col_a, col_b, col_c = st.columns([1.4, 1.4, 1.0])
        with col_a:
            if st.button(
                f"Practice {raga['name']} →",
                key=f"journey_prac_{node_id}",
                type="primary" if is_unlocked else "secondary",
                disabled=not is_unlocked,
                use_container_width=True,
            ):
                st.session_state["practice_selected_raga"] = raga["name"]
                st.session_state["practice_target_swara"] = node["target_swara"]
                st.session_state["practice_recommended_exercise"] = f"{node['title']}: {raga['guidance']}"
                st.session_state["current_page"] = "practice"
                st.rerun()
        with col_b:
            if st.button(
                "Mark Completed" if not is_completed else "Completed ✓ (Undo)",
                key=f"journey_toggle_{node_id}",
                disabled=not is_unlocked,
                use_container_width=True,
            ):
                if is_completed:
                    remove_lesson_completion(user_id, node_id)
                else:
                    mark_lesson_status(user_id, node_id, status="completed", best_accuracy=stats["best_accuracy"])
                st.rerun()
        with col_c:
            if st.button("Listen Scale Audio", key=f"journey_audio_btn_{node_id}", use_container_width=True):
                st.session_state[f"journey_play_{node_id}"] = True

        if st.session_state.get(f"journey_play_{node_id}", False):
            wav_data = synthesize_swara_sequence_wav(raga["arohanam"] + raga["avarohanam"][1:], tonic_hz=tonic_hz, note_duration=0.48)
            st.audio(wav_data, format="audio/wav")
