"""Personalized Dashboard component for SwaraSadhana.


Displays practice summary, total sessions, weekly progress, accuracy trends,
and recent practice history without AI coaching cards.
"""

import html
from typing import Any, Dict
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from database import (
    get_practice_session_audio,
    get_user_dashboard_stats,
    get_user_practice_sessions,
    get_user_progress_data,
    get_weekly_practice_summary,
)
from reference_mapping import normalize_shruti_label
from theme import render_brand_lockup


def render_dashboard(user: Dict[str, Any]) -> None:
    """Render the personalized studio dashboard for the authenticated user."""
    user_id = user["id"]
    user_name = html.escape(str(user.get("full_name", "Sadhaka")))
    shruti = html.escape(normalize_shruti_label(user.get("preferred_shruti", "1 Kattai (C)")))
    avatar = html.escape(str(user.get("avatar_icon", "🎵")))

    stats = get_user_dashboard_stats(user_id)
    weekly = get_weekly_practice_summary(user_id)
    progress_data = get_user_progress_data(user_id)
    recent_sessions = get_user_practice_sessions(user_id=user_id, limit=5)

    # 1. Personalized Welcome Banner
    st.markdown(
        f"""
        <div style="background: linear-gradient(135deg, #19132D 0%, #241A3B 65%, #2D1F4B 100%);
                    border: 1px solid rgba(233, 180, 76, 0.35);
                    border-radius: 18px; padding: 24px 26px; margin-bottom: 20px;
                    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 16px;">
            <div>
                <div style="margin-bottom: 10px;">{render_brand_lockup(compact=True)}</div>
                <div style="font-family: 'Playfair Display', Georgia, serif; font-size: 1.9rem; font-weight: 800; color: #F7F1E8; line-height: 1.15;">
                    Namaste, <span style="color: #E9B44C;">{user_name}</span>
                </div>
                <div style="color: #B8AECF; font-size: 0.94rem; margin-top: 5px;">
                    Shruti Anchor: <strong style="color: #F7F1E8;">{shruti}</strong> &nbsp;•&nbsp;
                    Weekly Sessions: <strong style="color: #FFB547;">{weekly['sessions_this_week']}</strong>
                    ({weekly['active_days_7d']}/7 active days)
                </div>
            </div>
            <div style="width: 62px; height: 62px; border-radius: 50%; background: #100B20;
                        border: 2px solid #E9B44C; display: flex; align-items: center; justify-content: center; font-size: 2rem;">
                {avatar}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 2. Practice Summary KPI Strip
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Overall Accuracy</div>
                <div class="metric-val" style="color: #E9B44C;">{stats['avg_accuracy']}%</div>
                <div class="metric-sub">Best: {stats['best_accuracy']}%</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Practice Streak</div>
                <div class="metric-val" style="color: #FFB547;">{stats['current_streak_days']} <span style="font-size: 0.85rem; font-weight: 600;">days</span></div>
                <div class="metric-sub">Daily riyaz</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Weekly Progress</div>
                <div class="metric-val" style="color: #A66CFF;">{weekly['weekly_avg_accuracy']}%</div>
                <div class="metric-sub">{weekly['sessions_this_week']} takes ({weekly['weekly_duration_min']}m)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c4:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Total Sessions</div>
                <div class="metric-val" style="color: #F7F1E8;">{stats['total_sessions']}</div>
                <div class="metric-sub">Evaluated takes</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c5:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Practice Time</div>
                <div class="metric-val" style="color: #20D9F2;">{stats['total_practice_time_str']}</div>
                <div class="metric-sub">Total voiced time</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

    # 3. Quick Navigation Actions (Practice, History, Progress only)
    nav_c1, nav_c2, nav_c3 = st.columns(3)
    with nav_c1:
        if st.button("Start Practice →", key="dash_quick_practice_btn", type="primary", use_container_width=True):
            st.session_state["current_page"] = "practice"
            st.rerun()
    with nav_c2:
        if st.button("Practice History →", key="dash_quick_history_btn", use_container_width=True):
            st.session_state["current_page"] = "history"
            st.rerun()
    with nav_c3:
        if st.button("Progress & Trends →", key="dash_quick_progress_btn", use_container_width=True):
            st.session_state["current_page"] = "progress"
            st.rerun()

    st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)

    # 4. Split Row: Accuracy Trends & Recent Practice History
    col_left, col_right = st.columns([1.05, 1.3], gap="large")

    with col_left:
        st.markdown(
            "<h3 style='font-size: 1.25rem; color: #F7F1E8; margin-bottom: 12px;'>Accuracy Trends</h3>",
            unsafe_allow_html=True,
        )
        sessions_list = progress_data.get("sessions", [])
        if sessions_list:
            df_trend = pd.DataFrame(sessions_list).tail(15).copy()
            df_trend["take_num"] = range(1, len(df_trend) + 1)

            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=df_trend["take_num"],
                    y=df_trend["accuracy_percent"],
                    mode="lines+markers",
                    name="Accuracy %",
                    line=dict(color="#20D9F2", width=3),
                    marker=dict(color="#E9B44C", size=7, line=dict(color="#100B20", width=1.5)),
                    text=df_trend["target_swara"],
                    hovertemplate="Take %{x} (%{text})<br>Accuracy: %{y:.1f}%<extra></extra>",
                )
            )
            fig.update_layout(
                paper_bgcolor="#241A3B",
                plot_bgcolor="#19132D",
                font=dict(color="#F7F1E8", size=12),
                margin=dict(l=38, r=16, t=18, b=36),
                height=265,
                xaxis=dict(
                    title="Recent Takes",
                    gridcolor="rgba(184, 174, 207, 0.14)",
                    zeroline=False,
                    dtick=1,
                ),
                yaxis=dict(
                    title="Accuracy %",
                    range=[0, 105],
                    gridcolor="rgba(184, 174, 207, 0.14)",
                    zeroline=False,
                ),
                showlegend=False,
            )
            st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            mastered = progress_data.get("swaras_mastered", [])
            mastered_names = ", ".join(m["swara"] for m in mastered[:5]) if mastered else "Keep practicing to unlock"
            st.markdown(
                f"""
                <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 12px; padding: 12px 14px; margin-top: 4px;">
                    <div style="font-size: 0.78rem; font-weight: 700; color: #E9B44C; text-transform: uppercase; letter-spacing: 0.06em;">
                        Progress Summary
                    </div>
                    <div style="font-size: 0.86rem; color: #F7F1E8; margin-top: 4px;">
                        Mastered Swaras (≥85%): <strong style="color: #4ADE80;">{html.escape(mastered_names)}</strong>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                """
                <div style="background: #19132D; border: 1.5px dashed #3E2F5E; border-radius: 16px;
                            padding: 36px 20px; text-align: center; color: #B8AECF;">
                    <div style="font-weight: 700; font-size: 1.02rem; color: #F7F1E8; margin-bottom: 6px;">
                        Accuracy Trend Unavailable
                    </div>
                    <div style="font-size: 0.88rem; line-height: 1.5;">
                        Complete practice recordings to view your pitch accuracy curve and progress trends.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with col_right:
        st.markdown(
            "<h3 style='font-size: 1.25rem; color: #F7F1E8; margin-bottom: 12px;'>Recent Practice</h3>",
            unsafe_allow_html=True,
        )

        if not recent_sessions:
            st.markdown(
                """
                <div style="background: #19132D; border: 1.5px dashed #3E2F5E; border-radius: 16px;
                            padding: 36px 20px; text-align: center; color: #B8AECF;">
                    <div style="font-weight: 700; font-size: 1.08rem; color: #F7F1E8; margin-bottom: 6px;">
                        No practice sessions recorded yet
                    </div>
                    <div style="font-size: 0.90rem; max-width: 420px; margin: 0 auto 14px auto; line-height: 1.5;">
                        Open Practice, select your shruti and target swara, and sing a sustained note to see live pitch tracking and accuracy results.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("Start First Practice Session →", key="dash_empty_start_btn", type="primary", use_container_width=True):
                st.session_state["current_page"] = "practice"
                st.rerun()
        else:
            for sess in recent_sessions:
                sess_id = sess["id"]
                swara = html.escape(str(sess["target_swara"]))
                variant = html.escape(str(sess["swara_variant"] or ""))
                shruti_s = html.escape(normalize_shruti_label(sess["shruti"]))
                acc = float(sess["accuracy_percent"])
                diff = float(sess["pitch_diff_cents"])
                date_str = html.escape(str(sess["timestamp"])[:16])
                result = html.escape(str(sess["result_label"]))
                has_audio = bool(sess["has_audio"])

                if acc >= 90.0:
                    badge_bg, badge_color, badge_border = "#192E2B", "#4ADE80", "#4ADE80"
                elif acc >= 75.0:
                    badge_bg, badge_color, badge_border = "#2E2417", "#E9B44C", "#E9B44C"
                else:
                    badge_bg, badge_color, badge_border = "#261B3E", "#A66CFF", "#A66CFF"

                diff_str = f"+{diff:.1f}c" if diff > 0 else f"{diff:.1f}c"

                st.markdown(
                    f"""
                    <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 14px;
                                padding: 13px 16px; margin-bottom: 10px;
                                display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;">
                        <div>
                            <span style="font-weight: 800; font-size: 1.1rem; color: #F7F1E8; font-family: 'Playfair Display', Georgia, serif;">{swara}</span>
                            <span style="color: #E9B44C; font-size: 0.85rem; margin-left: 6px;">{variant}</span>
                            <span style="background: #19132D; color: #B8AECF; border: 1px solid #3E2F5E; font-size: 0.76rem; font-weight: 600; padding: 2px 9px; border-radius: 8px; margin-left: 6px;">{shruti_s}</span>
                        </div>
                        <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                            <span style="font-size: 0.84rem; color: #B8AECF;">Dev: <strong style="color: #F7F1E8;">{diff_str}</strong></span>
                            <span style="background: {badge_bg}; color: {badge_color}; border: 1px solid {badge_border}; font-weight: 700; font-size: 0.82rem; padding: 3px 10px; border-radius: 999px;">
                                {acc:.1f}% • {result}
                            </span>
                            <span style="font-size: 0.76rem; color: #B8AECF;">{date_str}</span>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                if has_audio:
                    audio_bytes = get_practice_session_audio(sess_id, user_id)
                    if audio_bytes:
                        st.audio(audio_bytes)

            col_h1, col_h2 = st.columns(2)
            with col_h1:
                if st.button("View Full Practice History →", key="dash_view_all_history_btn", use_container_width=True):
                    st.session_state["current_page"] = "history"
                    st.rerun()
            with col_h2:
                if st.button("Open Detailed Progress →", key="dash_view_progress_btn", use_container_width=True):
                    st.session_state["current_page"] = "progress"
                    st.rerun()
