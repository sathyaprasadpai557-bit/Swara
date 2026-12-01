"""Progress & Analytics component for SwaraSadhana.

Displays Overall Accuracy, Pitch Accuracy, Swara Stability, Practice Duration,
Daily Practice History, Weekly Progress, Monthly Progress, Practice Streak,
Swara Mastery Breakdown, and Achievement History.
"""

import html
from typing import Any, Dict
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database import get_user_dashboard_stats, get_user_milestones, get_user_progress_data
from theme import render_page_header


def render_progress_page(user: Dict[str, Any]) -> None:
    """Render comprehensive progress and intonation analytics page."""
    render_page_header(
        title="Progress & Analytics",
        subtitle="Track pitch accuracy, swara stability, daily consistency, and learning achievements.",
        icon_key="progress",
        badge="Analytics",
    )

    user_id = user["id"]
    stats = get_user_dashboard_stats(user_id)
    progress_data = get_user_progress_data(user_id)
    milestones = get_user_milestones(user_id)
    sessions = progress_data["sessions"]

    if not sessions:
        st.markdown(
            """
            <div style="background: #19132D; border: 1.5px dashed #3E2F5E; border-radius: 18px;
                        padding: 44px 24px; text-align: center; margin: 20px auto; max-width: 560px;">
                <h3 style="font-size: 1.4rem; color: #F7F1E8; margin-bottom: 8px;">Your Analytics Journey Begins Here</h3>
                <p style="color: #B8AECF; font-size: 0.94rem; line-height: 1.55; margin: 0 auto 20px auto;">
                    Record your first sustained swara in Riyaz Studio. Your pitch accuracy curves, swara stability charts,
                    daily history, and achievement milestones will populate automatically.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        col_c1, col_c2, col_c3 = st.columns([1, 2, 1])
        with col_c2:
            if st.button("Start Your First Practice →", use_container_width=True, key="prog_empty_start_btn", type="primary"):
                st.session_state["current_page"] = "practice"
                st.rerun()
        return

    df_sess = pd.DataFrame(sessions)
    df_sess["session_idx"] = range(1, len(df_sess) + 1)
    df_sess["date_formatted"] = df_sess["timestamp"].astype(str).str[:16]
    df_sess["day"] = df_sess["timestamp"].astype(str).str[:10]
    avg_stability = round(float(df_sess["stability_std"].mean()), 1)

    # 1. Core Summary Strip
    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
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
    with m2:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Pitch Accuracy</div>
                <div class="metric-val" style="color: #20D9F2;">{df_sess['accuracy_percent'].iloc[-1]:.1f}%</div>
                <div class="metric-sub">Latest take</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Swara Stability</div>
                <div class="metric-val" style="color: #A66CFF;">±{avg_stability}c</div>
                <div class="metric-sub">Mean std dev</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Practice Streak</div>
                <div class="metric-val" style="color: #FFB547;">{stats['current_streak_days']} d</div>
                <div class="metric-sub">Daily streak</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m5:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-label">Practice Duration</div>
                <div class="metric-val" style="color: #4ADE80;">{stats['total_practice_time_str']}</div>
                <div class="metric-sub">{stats['total_sessions']} takes</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)

    # 2. Pitch Accuracy & Swara Stability Trends
    col_t1, col_t2 = st.columns(2)

    with col_t1:
        st.markdown("<h3 style='font-size: 1.2rem; color: #F7F1E8; margin-bottom: 8px;'>Pitch Accuracy Trend</h3>", unsafe_allow_html=True)
        fig_trend = go.Figure()
        fig_trend.add_hrect(y0=90, y1=100, fillcolor="#4ADE80", opacity=0.08, line_width=0)
        fig_trend.add_trace(
            go.Scatter(
                x=df_sess["session_idx"],
                y=df_sess["accuracy_percent"],
                mode="lines+markers",
                name="Accuracy (%)",
                line=dict(color="#20D9F2", width=3, shape="spline"),
                marker=dict(size=7, color="#E9B44C", line=dict(color="#100B20", width=1.5)),
                hovertemplate="Take %{x}<br>Swara: %{customdata[0]}<br>Accuracy: %{y:.1f}%<extra></extra>",
                customdata=df_sess[["target_swara", "date_formatted"]],
            )
        )
        fig_trend.update_layout(
            xaxis=dict(title="Take #", dtick=1, gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
            yaxis=dict(title="Accuracy (%)", range=[0, 105], gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
            paper_bgcolor="#19132D",
            plot_bgcolor="#100B20",
            margin=dict(l=42, r=18, t=18, b=38),
            height=290,
        )
        st.plotly_chart(fig_trend, use_container_width=True, key="prog_acc_trend")

    with col_t2:
        st.markdown("<h3 style='font-size: 1.2rem; color: #F7F1E8; margin-bottom: 8px;'>Swara Stability Trend (±cents)</h3>", unsafe_allow_html=True)
        fig_stab = go.Figure()
        fig_stab.add_hrect(y0=0, y1=12, fillcolor="#4ADE80", opacity=0.08, line_width=0)
        fig_stab.add_trace(
            go.Scatter(
                x=df_sess["session_idx"],
                y=df_sess["stability_std"],
                mode="lines+markers",
                name="Stability Std (c)",
                line=dict(color="#A66CFF", width=3, shape="spline"),
                marker=dict(size=7, color="#FFB547", line=dict(color="#100B20", width=1.5)),
                hovertemplate="Take %{x}<br>Swara: %{customdata[0]}<br>Stability: ±%{y:.1f}c<extra></extra>",
                customdata=df_sess[["target_swara", "date_formatted"]],
            )
        )
        fig_stab.update_layout(
            xaxis=dict(title="Take #", dtick=1, gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
            yaxis=dict(title="Variation (±cents, lower is steadier)", rangemode="tozero", gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
            paper_bgcolor="#19132D",
            plot_bgcolor="#100B20",
            margin=dict(l=42, r=18, t=18, b=38),
            height=290,
        )
        st.plotly_chart(fig_stab, use_container_width=True, key="prog_stab_trend")

    # 3. Daily Practice History, Weekly Progress & Monthly Progress
    col_d, col_w, col_m = st.columns(3)

    with col_d:
        st.markdown("<h4 style='font-size: 1.1rem; color: #F7F1E8; margin-bottom: 8px;'>Daily Practice History</h4>", unsafe_allow_html=True)
        daily_df = df_sess.groupby("day", as_index=False).agg(takes=("id", "count"), avg_acc=("accuracy_percent", "mean"))
        fig_d = px.bar(daily_df, x="day", y="takes", labels={"day": "Date", "takes": "Sessions"})
        fig_d.update_traces(marker_color="#A66CFF")
        fig_d.update_layout(
            xaxis=dict(gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
            yaxis=dict(dtick=1, gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
            paper_bgcolor="#19132D",
            plot_bgcolor="#100B20",
            margin=dict(l=28, r=14, t=16, b=34),
            height=250,
        )
        st.plotly_chart(fig_d, use_container_width=True, key="prog_daily_bar")

    weekly_data = progress_data.get("weekly", [])
    monthly_data = progress_data.get("monthly", [])

    with col_w:
        st.markdown("<h4 style='font-size: 1.1rem; color: #F7F1E8; margin-bottom: 8px;'>Weekly Progress</h4>", unsafe_allow_html=True)
        if weekly_data:
            df_w = pd.DataFrame(weekly_data)
            fig_w = px.bar(df_w, x="week_num", y="avg_acc", labels={"week_num": "Week", "avg_acc": "Avg Accuracy (%)"})
            fig_w.update_traces(marker_color="#20D9F2")
            fig_w.update_layout(
                xaxis=dict(gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
                yaxis=dict(range=[0, 105], gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
                paper_bgcolor="#19132D",
                plot_bgcolor="#100B20",
                margin=dict(l=28, r=14, t=16, b=34),
                height=250,
            )
            st.plotly_chart(fig_w, use_container_width=True, key="prog_weekly_bar")
        else:
            st.info("Weekly trend appears across practice weeks.")

    with col_m:
        st.markdown("<h4 style='font-size: 1.1rem; color: #F7F1E8; margin-bottom: 8px;'>Monthly Progress</h4>", unsafe_allow_html=True)
        if monthly_data:
            df_m = pd.DataFrame(monthly_data)
            fig_m = px.bar(df_m, x="month_name", y="avg_acc", labels={"month_name": "Month", "avg_acc": "Avg Accuracy (%)"})
            fig_m.update_traces(marker_color="#E9B44C")
            fig_m.update_layout(
                xaxis=dict(gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
                yaxis=dict(range=[0, 105], gridcolor="rgba(184, 174, 207, 0.12)", color="#F7F1E8"),
                paper_bgcolor="#19132D",
                plot_bgcolor="#100B20",
                margin=dict(l=28, r=14, t=16, b=34),
                height=250,
            )
            st.plotly_chart(fig_m, use_container_width=True, key="prog_monthly_bar")
        else:
            st.info("Monthly trend appears across practice months.")

    # 4. Swara Mastery Breakdown & Achievement History
    st.markdown("<h3 style='font-size: 1.25rem; color: #F7F1E8; margin: 20px 0 12px 0;'>Swara Mastery &amp; Achievement History</h3>", unsafe_allow_html=True)
    col_m1, col_m2, col_m3 = st.columns(3)

    mastered = progress_data.get("swaras_mastered", [])
    needing_work = progress_data.get("swaras_needing_improvement", [])

    with col_m1:
        rows = "".join(
            f"<div style='display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid #3E2F5E;font-size:0.9rem;'>"
            f"<strong style='color:#F7F1E8;'>{html.escape(str(i['swara']))}</strong>"
            f"<span style='color:#4ADE80;font-weight:700;'>{i['accuracy']}% ({i['count']}x)</span></div>"
            for i in mastered
        ) or "<p style='color:#B8AECF;font-size:0.86rem;margin:8px 0 0 0;'>Maintain 85%+ across 2+ sessions to master a swara.</p>"

        st.markdown(
            f"""
            <div class="ss-card" style="border-left: 4px solid #4ADE80; min-height: 170px;">
                <div style="font-weight:700;color:#4ADE80;font-size:1.0rem;margin-bottom:8px;">Swaras Mastered (≥85%)</div>
                {rows}
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_m2:
        rows_need = "".join(
            f"<div style='display:flex;justify-content:space-between;padding:6px 0;border-bottom:1px solid #3E2F5E;font-size:0.9rem;'>"
            f"<strong style='color:#F7F1E8;'>{html.escape(str(i['swara']))}</strong>"
            f"<span style='color:#FFB547;font-weight:700;'>{i['accuracy']}% ({i['count']}x)</span></div>"
            for i in needing_work
        ) or "<p style='color:#B8AECF;font-size:0.86rem;margin:8px 0 0 0;'>All evaluated swaras are maintaining ≥75% accuracy.</p>"

        st.markdown(
            f"""
            <div class="ss-card" style="border-left: 4px solid #FFB547; min-height: 170px;">
                <div style="font-weight:700;color:#FFB547;font-size:1.0rem;margin-bottom:8px;">Swaras Needing Focus (&lt;75%)</div>
                {rows_need}
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_m3:
        ach_rows = "".join(
            f"<div style='display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid #3E2F5E;font-size:0.86rem;'>"
            f"<span style='color:#F7F1E8;font-weight:600;'>{html.escape(ms['title'])}</span>"
            f"<span style='color:{'#4ADE80' if ms['unlocked'] else '#B8AECF'};font-weight:700;'>{'Unlocked' if ms['unlocked'] else ms['progress_text']}</span></div>"
            for ms in milestones
        )
        st.markdown(
            f"""
            <div class="ss-card" style="border-left: 4px solid #E9B44C; min-height: 170px;">
                <div style="font-weight:700;color:#E9B44C;font-size:1.0rem;margin-bottom:8px;">Achievement History</div>
                {ach_rows}
            </div>
            """,
            unsafe_allow_html=True,
        )
