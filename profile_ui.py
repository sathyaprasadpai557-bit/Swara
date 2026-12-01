"""User Profile & Practice Preferences component for SwaraSadhana.

Allows users to manage their singer profile, choose avatar icons, customize
practice preferences (default shruti, octave, count-in), and log out.
"""

import html
from typing import Any, Dict
import streamlit as st
from database import (
    get_user_dashboard_stats,
    get_user_preferences,
    update_user_preferences,
    update_user_profile,
)
from reference_mapping import CARNATIC_KATTAI_MAP, normalize_shruti_label
from theme import render_page_header


AVATAR_OPTIONS = ["🎵", "🪕", "🎼", "🎙️", "🪘", "🌸", "✨", "🕉️"]


def render_profile_page(user: Dict[str, Any]) -> None:
    """Render the user profile and preferences interface."""
    user_id = user["id"]
    stats = get_user_dashboard_stats(user_id)
    prefs = get_user_preferences(user_id)

    render_page_header(
        title="Profile & Studio Settings",
        subtitle="Manage your singer profile, default kattai/shruti, and practice preferences.",
        icon_key="profile",
        badge="Settings",
    )

    full_name_esc = html.escape(str(user["full_name"]))
    email_esc = html.escape(str(user["email"]))
    avatar_esc = html.escape(str(user.get("avatar_icon", "🎵")))

    st.markdown(
        f"""
        <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 18px; padding: 22px 24px;
                    display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 16px;
                    margin-bottom: 24px;">
            <div style="display: flex; align-items: center; gap: 18px;">
                <div style="font-size: 2.6rem; background: #19132D; width: 68px; height: 68px; border-radius: 50%;
                            display: flex; align-items: center; justify-content: center; border: 2px solid #E9B44C;">
                    {avatar_esc}
                </div>
                <div>
                    <h3 style="font-size: 1.35rem; color: #F7F1E8; margin: 0 0 4px 0;">{full_name_esc}</h3>
                    <p style="color: #B8AECF; font-size: 0.90rem; font-weight: 600; margin: 0;">{email_esc}</p>
                </div>
            </div>
            <div style="display: flex; gap: 22px; text-align: center;">
                <div>
                    <div style="font-size: 1.45rem; font-weight: 800; color: #A66CFF;">{stats['total_sessions']}</div>
                    <div style="font-size: 0.74rem; text-transform: uppercase; color: #E9B44C; font-weight: 700;">Sessions</div>
                </div>
                <div>
                    <div style="font-size: 1.45rem; font-weight: 800; color: #20D9F2;">{stats['avg_accuracy']}%</div>
                    <div style="font-size: 0.74rem; text-transform: uppercase; color: #E9B44C; font-weight: 700;">Avg Score</div>
                </div>
                <div>
                    <div style="font-size: 1.45rem; font-weight: 800; color: #E9B44C;">{stats['best_accuracy']}%</div>
                    <div style="font-size: 0.74rem; text-transform: uppercase; color: #E9B44C; font-weight: 700;">Best Score</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("profile_preferences_form"):
        st.markdown("<h4 style='font-size: 1.15rem; color: #F7F1E8; margin-bottom: 12px;'>Profile Details</h4>", unsafe_allow_html=True)
        col_p1, col_p2 = st.columns(2)
        with col_p1:
            full_name = st.text_input("Your Name", value=user["full_name"])
        with col_p2:
            current_avatar = user.get("avatar_icon", "🎵")
            avatar_idx = AVATAR_OPTIONS.index(current_avatar) if current_avatar in AVATAR_OPTIONS else 0
            selected_avatar = st.selectbox("Profile Avatar Icon", options=AVATAR_OPTIONS, index=avatar_idx)

        st.markdown("<h4 style='font-size: 1.15rem; color: #F7F1E8; margin: 18px 0 12px 0;'>Practice Defaults</h4>", unsafe_allow_html=True)

        kattai_keys = list(CARNATIC_KATTAI_MAP.keys())
        curr_shruti = normalize_shruti_label(user.get("preferred_shruti", "1 Kattai (C)"))
        shruti_idx = kattai_keys.index(curr_shruti) if curr_shruti in kattai_keys else 0
        preferred_shruti = st.selectbox(
            "Default Preferred Shruti",
            options=kattai_keys,
            index=shruti_idx,
            help="Your default Adhara Shadjam base pitch when launching Practice.",
        )

        col_chk1, col_chk2 = st.columns(2)
        with col_chk1:
            count_in_enabled = st.checkbox(
                "Enable Pre-Attempt Count-In by Default",
                value=prefs.get("count_in_enabled", True),
                help="Plays reference tone and 3-2-1 visual countdown.",
            )
        with col_chk2:
            count_in_sound_enabled = st.checkbox(
                "Enable Count-In Audio Beeps",
                value=prefs.get("count_in_sound_enabled", True),
                help="Plays audible audio cue beeps during count-in.",
            )

        save_btn = st.form_submit_button("Save Profile & Preferences", use_container_width=True)

        if save_btn:
            prof_ok = update_user_profile(
                user_id=user_id,
                full_name=full_name,
                preferred_shruti=preferred_shruti,
                avatar_icon=selected_avatar,
            )
            pref_ok = update_user_preferences(
                user_id=user_id,
                count_in_enabled=count_in_enabled,
                count_in_sound_enabled=count_in_sound_enabled,
                default_octave=prefs.get("default_octave", "Madhya Sthayi (Middle Octave)"),
            )
            if prof_ok and pref_ok:
                st.session_state.user["full_name"] = full_name
                st.session_state.user["preferred_shruti"] = preferred_shruti
                st.session_state.user["avatar_icon"] = selected_avatar
                st.success("Profile and practice preferences updated successfully!")
                st.rerun()

    st.markdown("<div style='margin-top: 28px; padding-top: 18px; border-top: 1px solid #3E2F5E;'>", unsafe_allow_html=True)
    col_l1, col_l2, col_l3 = st.columns([1, 1, 1])
    with col_l2:
        if st.button("Log Out of SwaraSadhana", use_container_width=True, key="profile_logout_btn"):
            st.session_state["user"] = None
            st.session_state["current_page"] = "login"
            st.session_state["current_report"] = None
            st.session_state["current_audio_metadata"] = None
            st.session_state["current_audio_bytes"] = None
            st.session_state["last_audio_hash"] = None
            st.session_state["show_accuracy_popup"] = False
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)
