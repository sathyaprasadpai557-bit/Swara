"""Authentication UI component for SwaraSadhana.

Implements the Nada Studio login, signup, and password reset interface:
- Deep midnight purple (#100B20) canvas with subtle Carnatic geometric motifs
- Independent Veena emblem, SwaraSadhana typography, and स्वर साधना subtitle
- Rectangular Login and Create Account toggle buttons (no radio buttons)
- Email and password authentication with visibility toggle and Forgot Password flow
"""

import base64
from pathlib import Path
import streamlit as st
from database import authenticate_user, create_user, reset_password

ASSETS_DIR = Path(__file__).parent / "assets"
EMBLEM_SVG_PATH = ASSETS_DIR / "swarasadhana_emblem.svg"
HERO_SVG_PATH = ASSETS_DIR / "login_tanpura_hero.svg"


@st.cache_data
def get_emblem_base64() -> str:
    """Load Veena SVG emblem from disk and encode as base64 data URI."""
    if EMBLEM_SVG_PATH.is_file():
        svg_bytes = EMBLEM_SVG_PATH.read_bytes()
    else:
        svg_bytes = b'<svg width="100" height="100" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg"><circle cx="50" cy="50" r="45" fill="#19132D"/><circle cx="50" cy="50" r="20" fill="#E9B44C"/></svg>'
    return base64.b64encode(svg_bytes).decode("utf-8")


@st.cache_data
def get_tanpura_hero_base64() -> str:
    """Load Tanpura hero illustration and encode as base64 data URI."""
    if HERO_SVG_PATH.is_file():
        svg_bytes = HERO_SVG_PATH.read_bytes()
    else:
        svg_bytes = b'<svg width="100" height="100" viewBox="0 0 100 100" fill="none"><circle cx="50" cy="50" r="45" fill="#241A3B"/></svg>'
    return base64.b64encode(svg_bytes).decode("utf-8")


def render_auth_page() -> None:
    """Render the dual-column SwaraSadhana login and signup interface."""
    emblem_b64 = get_emblem_base64()
    hero_b64 = get_tanpura_hero_base64()

    st.markdown(
        """
        <style>
        /* Deep Midnight Purple Canvas + Subtle Carnatic Kolam/Mandala Geometry */
        [data-testid="stAppViewContainer"], .stApp {
            background-color: #100B20 !important;
            background-image:
                url("data:image/svg+xml,%3Csvg width='120' height='120' viewBox='0 0 120 120' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='none' stroke='%23E9B44C' stroke-opacity='0.05' stroke-width='1'%3E%3Ccircle cx='60' cy='60' r='44'/%3E%3Ccircle cx='60' cy='60' r='28' stroke-dasharray='4 4'/%3E%3Ccircle cx='60' cy='60' r='14'/%3E%3Cpath d='M60 16 L66 54 L104 60 L66 66 L60 104 L54 66 L16 60 L54 54 Z'/%3E%3C/g%3E%3C/svg%3E"),
                radial-gradient(circle at 26% 42%, rgba(166, 108, 255, 0.16) 0%, rgba(25, 19, 45, 0.88) 48%, #100B20 100%) !important;
            background-repeat: repeat, no-repeat !important;
            background-size: 120px 120px, cover !important;
            color: #F7F1E8 !important;
            overflow-x: hidden;
        }
        [data-testid="stHeader"] {
            background: transparent !important;
        }
        [data-testid="stSidebar"] {
            display: none !important;
        }
        [data-testid="stMainBlockContainer"],
        [data-testid="stAppViewBlockContainer"] {
            max-width: 1180px !important;
            padding-top: 1.5rem !important;
            padding-bottom: 2.5rem !important;
            padding-left: 1.8rem !important;
            padding-right: 1.8rem !important;
        }

        .st-key-auth_main_layout > div[data-testid="stHorizontalBlock"] {
            align-items: center !important;
        }

        /* Brand Header (Top Left) */
        .brand-header-left {
            display: flex;
            align-items: center;
            gap: 14px;
            margin-bottom: 10px;
        }
        .brand-emblem-img {
            width: 52px;
            height: 52px;
            border-radius: 14px;
            border: 1.5px solid rgba(233, 180, 76, 0.55);
            background: #19132D;
            padding: 2px;
            box-shadow: 0 6px 18px rgba(0, 0, 0, 0.45);
        }
        .brand-text-block {
            display: flex;
            flex-direction: column;
        }
        .brand-title {
            font-family: "Playfair Display", Georgia, serif;
            font-size: 1.38rem;
            font-weight: 800;
            letter-spacing: 0.02em;
            color: #F7F1E8;
            line-height: 1.1;
        }
        .brand-title span {
            color: #E9B44C;
        }
        .brand-subtitle {
            font-size: 0.80rem;
            color: #B8AECF;
            letter-spacing: 0.06em;
            font-weight: 600;
            margin-top: 3px;
        }

        /* Hero Artwork Container */
        .hero-tanpura-wrap {
            width: 100%;
            max-width: 480px;
            margin: 0 auto;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .hero-tanpura-img {
            width: 100%;
            height: auto;
            max-height: 440px;
            object-fit: contain;
        }

        /* Hero Quotation & Badges */
        .hero-quote-box {
            margin-top: 4px;
            max-width: 500px;
        }
        .hero-quote-text {
            font-family: "Playfair Display", Georgia, serif;
            font-size: 1.28rem;
            font-style: italic;
            color: #F7F1E8;
            line-height: 1.42;
            margin-bottom: 14px;
        }
        .hero-badges-row {
            display: flex;
            align-items: center;
            gap: 10px;
            flex-wrap: wrap;
        }
        .hero-pill-badge {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            padding: 6px 14px;
            border-radius: 10px;
            font-size: 0.78rem;
            font-weight: 700;
            background: #19132D;
            border: 1px solid #3E2F5E;
        }
        .hero-pill-badge.gold {
            border-color: rgba(233, 180, 76, 0.45);
            color: #E9B44C;
        }
        .hero-pill-badge.violet {
            border-color: rgba(166, 108, 255, 0.45);
            color: #A66CFF;
        }

        /* Auth Card (#19132D Dark Indigo Surface) */
        .st-key-riyaz_card_container {
            background: #19132D !important;
            border: 1px solid #3E2F5E !important;
            border-radius: 20px !important;
            padding: 30px 28px 24px 28px !important;
            box-shadow: 0 20px 50px rgba(6, 4, 16, 0.68) !important;
        }

        .riyaz-overline {
            font-size: 0.74rem;
            font-weight: 800;
            color: #E9B44C;
            letter-spacing: 0.16em;
            text-transform: uppercase;
            margin-bottom: 6px;
        }
        .riyaz-heading {
            font-family: "Playfair Display", Georgia, serif;
            font-size: 2.05rem;
            font-weight: 700;
            color: #F7F1E8;
            letter-spacing: -0.01em;
            margin-bottom: 6px;
            line-height: 1.15;
        }
        .riyaz-heading span.gold-highlight {
            color: #E9B44C;
        }
        .riyaz-subheading {
            font-size: 0.90rem;
            color: #B8AECF;
            margin-bottom: 18px;
            line-height: 1.45;
        }

        /* Rectangular Login / Create Account Toggle Buttons (No Radio Buttons) */
        .st-key-auth_toggle_buttons {
            background: #100B20 !important;
            border: 1px solid #3E2F5E !important;
            border-radius: 12px !important;
            padding: 5px !important;
            margin-bottom: 18px !important;
        }
        .st-key-auth_toggle_buttons > div[data-testid="stHorizontalBlock"] {
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            gap: 6px !important;
        }
        .st-key-auth_toggle_buttons [data-testid="stColumn"] {
            min-width: 0 !important;
            flex: 1 1 0 !important;
        }
        .st-key-auth_toggle_buttons [data-testid="stButton"] button {
            height: 42px !important;
            min-height: 42px !important;
            border-radius: 9px !important;
            font-size: 0.90rem !important;
            box-shadow: none !important;
        }
        .st-key-auth_toggle_buttons button[data-testid="stBaseButton-primary"] {
            background: linear-gradient(135deg, #FFB547 0%, #E9B44C 100%) !important;
            color: #100B20 !important;
            border: 1px solid rgba(255, 224, 153, 0.5) !important;
        }
        .st-key-auth_toggle_buttons button[data-testid="stBaseButton-primary"] p {
            color: #100B20 !important;
            font-weight: 800 !important;
        }
        .st-key-auth_toggle_buttons button[data-testid="stBaseButton-secondary"] {
            background: transparent !important;
            color: #B8AECF !important;
            border: 1px solid transparent !important;
        }
        .st-key-auth_toggle_buttons button[data-testid="stBaseButton-secondary"] p {
            color: #B8AECF !important;
            font-weight: 600 !important;
        }
        .st-key-auth_toggle_buttons button[data-testid="stBaseButton-secondary"]:hover {
            background: #241A3B !important;
            color: #F7F1E8 !important;
        }
        .st-key-auth_toggle_buttons button[data-testid="stBaseButton-secondary"]:hover p {
            color: #F7F1E8 !important;
        }

        /* Remove default form padding/border inside auth card */
        .st-key-riyaz_card_container [data-testid="stForm"] {
            border: none !important;
            padding: 0 !important;
            background: transparent !important;
        }

        /* Input Labels */
        .st-key-riyaz_card_container [data-testid="stTextInput"] {
            margin-bottom: 14px !important;
        }
        .st-key-riyaz_card_container [data-testid="stTextInput"] label,
        .st-key-riyaz_card_container [data-testid="stTextInput"] label p {
            color: #F7F1E8 !important;
            font-size: 0.78rem !important;
            font-weight: 700 !important;
            letter-spacing: 0.08em !important;
            text-transform: uppercase !important;
            margin-bottom: 6px !important;
        }

        /* Rich Purple Input Fields (#241A3B) */
        .st-key-riyaz_card_container [data-testid="stTextInputRootElement"],
        .st-key-riyaz_card_container div[data-baseweb="input"],
        .st-key-riyaz_card_container div[data-baseweb="base-input"] {
            background: #241A3B !important;
            background-color: #241A3B !important;
            border: 1px solid #3E2F5E !important;
            border-radius: 11px !important;
            overflow: hidden !important;
            height: 48px !important;
            min-height: 48px !important;
            display: flex !important;
            align-items: center !important;
            box-shadow: none !important;
        }
        .st-key-riyaz_card_container [data-testid="stTextInputRootElement"]:focus-within,
        .st-key-riyaz_card_container div[data-baseweb="input"]:focus-within {
            border-color: #E9B44C !important;
            box-shadow: 0 0 0 2px rgba(233, 180, 76, 0.22) !important;
        }
        .st-key-riyaz_card_container [data-testid="stTextInputField"],
        .st-key-riyaz_card_container [data-testid="stTextInput"] input {
            background: #241A3B !important;
            background-color: #241A3B !important;
            border: none !important;
            color: #F7F1E8 !important;
            -webkit-text-fill-color: #F7F1E8 !important;
            caret-color: #F7F1E8 !important;
            padding: 0 14px !important;
            font-size: 0.95rem !important;
            height: 46px !important;
            width: 100% !important;
            box-shadow: none !important;
        }
        .st-key-riyaz_card_container input:-webkit-autofill,
        .st-key-riyaz_card_container input:-webkit-autofill:hover,
        .st-key-riyaz_card_container input:-webkit-autofill:focus {
            -webkit-box-shadow: 0 0 0 1000px #241A3B inset !important;
            -webkit-text-fill-color: #F7F1E8 !important;
        }
        .st-key-riyaz_card_container [data-testid="stTextInputField"]::placeholder,
        .st-key-riyaz_card_container [data-testid="stTextInput"] input::placeholder {
            color: #B8AECF !important;
            -webkit-text-fill-color: #B8AECF !important;
            opacity: 0.85 !important;
        }

        /* Password Visibility Eye Icon */
        .st-key-riyaz_card_container [data-testid="stTextInputRootElement"] > div,
        .st-key-riyaz_card_container [data-testid="stTextInputRootElement"] button {
            background: #241A3B !important;
            background-color: #241A3B !important;
            border: none !important;
            color: #E9B44C !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            height: 100% !important;
            padding: 0 10px 0 6px !important;
            cursor: pointer !important;
        }
        .st-key-riyaz_card_container [data-testid="stTextInputRootElement"] button [data-testid="stIconMaterial"],
        .st-key-riyaz_card_container [data-testid="stTextInputRootElement"] button span {
            color: #E9B44C !important;
            opacity: 1 !important;
        }

        /* Keep me signed in + Forgot password row */
        .st-key-login_options_row {
            margin-top: 2px !important;
            margin-bottom: 14px !important;
        }
        .st-key-login_options_row > div[data-testid="stHorizontalBlock"] {
            align-items: center !important;
            flex-wrap: nowrap !important;
        }
        .st-key-riyaz_card_container [data-testid="stCheckbox"] label .stMarkdownEllipsis,
        .st-key-riyaz_card_container [data-testid="stCheckbox"] label p,
        .st-key-riyaz_card_container [data-testid="stCheckbox"] label span {
            white-space: nowrap !important;
            overflow: visible !important;
            text-overflow: clip !important;
            color: #F7F1E8 !important;
            font-size: 0.86rem !important;
        }

        /* Forgot Password Link Button */
        .st-key-forgot_pw_btn_wrap [data-testid="stButton"] {
            display: flex !important;
            justify-content: flex-end !important;
            width: 100% !important;
        }
        .st-key-forgot_pw_btn_wrap [data-testid="stButton"] button {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            padding: 2px 0 !important;
            min-height: 0 !important;
            height: auto !important;
            width: auto !important;
        }
        .st-key-forgot_pw_btn_wrap [data-testid="stButton"] button p {
            color: #FFB547 !important;
            font-size: 0.86rem !important;
            font-weight: 600 !important;
            white-space: nowrap !important;
            margin: 0 !important;
        }
        .st-key-forgot_pw_btn_wrap [data-testid="stButton"] button:hover p {
            color: #E9B44C !important;
            text-decoration: underline !important;
        }

        /* Primary Submit Button */
        .st-key-primary_auth_btn_wrap {
            margin-top: 4px !important;
        }
        .st-key-primary_auth_btn_wrap [data-testid="stButton"] button,
        .st-key-primary_auth_btn_wrap [data-testid="stFormSubmitButton"] button {
            background: linear-gradient(135deg, #FFB547 0%, #E9B44C 55%, #C9912B 100%) !important;
            color: #100B20 !important;
            font-weight: 800 !important;
            font-size: 1.0rem !important;
            border-radius: 12px !important;
            border: 1px solid rgba(255, 224, 153, 0.45) !important;
            height: 48px !important;
            min-height: 48px !important;
            width: 100% !important;
            box-shadow: 0 6px 20px rgba(233, 180, 76, 0.28) !important;
        }
        .st-key-primary_auth_btn_wrap [data-testid="stButton"] button p,
        .st-key-primary_auth_btn_wrap [data-testid="stFormSubmitButton"] button p {
            color: #100B20 !important;
            font-weight: 800 !important;
            font-size: 1.0rem !important;
            margin: 0 !important;
        }

        .st-key-back_login_btn_wrap {
            margin-top: 10px !important;
        }
        .st-key-back_login_btn_wrap [data-testid="stButton"] button {
            background: #241A3B !important;
            border: 1px solid #3E2F5E !important;
            border-radius: 10px !important;
            height: 42px !important;
        }
        .st-key-back_login_btn_wrap [data-testid="stButton"] button p {
            color: #F7F1E8 !important;
            font-weight: 600 !important;
        }

        .auth-footer-notice {
            margin-top: 18px;
            font-size: 0.78rem;
            color: #B8AECF;
            text-align: center;
            line-height: 1.5;
        }

        @media (max-width: 900px) {
            .st-key-auth_main_layout > div[data-testid="stHorizontalBlock"] {
                flex-direction: column !important;
                gap: 22px !important;
            }
            .hero-tanpura-wrap {
                max-width: 260px !important;
            }
            .hero-tanpura-img {
                max-height: 260px !important;
            }
            .st-key-riyaz_card_container {
                padding: 24px 20px !important;
            }
        }
        @media (max-width: 480px) {
            [data-testid="stMainBlockContainer"],
            [data-testid="stAppViewBlockContainer"] {
                padding-left: 1rem !important;
                padding-right: 1rem !important;
                padding-top: 1rem !important;
            }
            .hero-tanpura-wrap {
                max-width: 200px !important;
            }
            .hero-tanpura-img {
                max-height: 200px !important;
            }
            .riyaz-heading {
                font-size: 1.72rem !important;
            }
            .st-key-riyaz_card_container {
                padding: 20px 16px !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if "auth_tab" not in st.session_state:
        st.session_state["auth_tab"] = "Login"

    with st.container(key="auth_main_layout"):
        col_hero, col_card = st.columns([1.05, 1.0], gap="large")

        with col_hero:
            st.markdown(
                f"""
                <div class="brand-header-left">
                    <img class="brand-emblem-img" src="data:image/svg+xml;base64,{emblem_b64}" alt="SwaraSadhana Veena Logo" />
                    <div class="brand-text-block">
                        <div class="brand-title">Swara<span>Sadhana</span></div>
                        <div class="brand-subtitle">स्वर साधना • Carnatic Vocal AI Studio</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.markdown(
                f"""
                <div class="hero-tanpura-wrap">
                    <img class="hero-tanpura-img" src="data:image/svg+xml;base64,{hero_b64}" alt="Carnatic Tanpura with Live Vocal Pitch Wave" />
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.markdown(
                """
                <div class="hero-quote-box">
                    <div class="hero-quote-text">
                        “Let the machine listen so that you may sing with a steady heart.”
                    </div>
                    <div class="hero-badges-row">
                        <div class="hero-pill-badge gold">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M2 12c3-6 6-6 9 0s6 6 9 0 3-3 4-3"/></svg>
                            Nada Studio Pitch Precision
                        </div>
                        <div class="hero-pill-badge violet">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>
                            Live Swara Pitch Contour
                        </div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        with col_card:
            with st.container(key="riyaz_card_container"):
                active_tab = st.session_state.get("auth_tab", "Login")
                if active_tab == "Create account":
                    heading_html = 'Create <span class="gold-highlight">Account</span>'
                    subheading_text = "Start your daily Carnatic riyaz and track your pitch accuracy."
                elif active_tab == "Forgot Password":
                    heading_html = 'Reset <span class="gold-highlight">Password</span>'
                    subheading_text = "Enter your registered email and choose a new password."
                else:
                    heading_html = 'Welcome <span class="gold-highlight">back</span>'
                    subheading_text = "Sign in to continue your Carnatic vocal practice journey."

                st.markdown(
                    f"""
                    <div class="riyaz-overline">NADA STUDIO</div>
                    <div class="riyaz-heading">{heading_html}</div>
                    <div class="riyaz-subheading">{subheading_text}</div>
                    """,
                    unsafe_allow_html=True,
                )

                # Rectangular Toggle Buttons (Login / Create Account) - No Radio Buttons
                with st.container(key="auth_toggle_buttons"):
                    col_t1, col_t2 = st.columns(2)
                    with col_t1:
                        if st.button(
                            "Login",
                            key="auth_toggle_login",
                            type="primary" if active_tab != "Create account" else "secondary",
                            use_container_width=True,
                        ):
                            st.session_state["auth_tab"] = "Login"
                            st.rerun()
                    with col_t2:
                        if st.button(
                            "Create Account",
                            key="auth_toggle_signup",
                            type="primary" if active_tab == "Create account" else "secondary",
                            use_container_width=True,
                        ):
                            st.session_state["auth_tab"] = "Create account"
                            st.rerun()

                active_tab = st.session_state.get("auth_tab", "Login")
                if active_tab == "Forgot Password":
                    render_forgot_password_form()
                elif active_tab == "Create account":
                    render_signup_form()
                else:
                    render_login_form()

                st.markdown(
                    """
                    <div class="auth-footer-notice">
                        Your audio recordings remain private in your studio workspace unless you save sessions to your personal history.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


def render_login_form() -> None:
    """Render email and password login form."""
    email = st.text_input("EMAIL", placeholder="you@example.com", key="login_email").strip()
    password = st.text_input("PASSWORD", type="password", placeholder="Enter your password", key="login_password")

    with st.container(key="login_options_row"):
        col_opt1, col_opt2 = st.columns([1.6, 1.0], gap="small", vertical_alignment="center")
        with col_opt1:
            st.checkbox("Keep me signed in", value=True, key="login_remember")
        with col_opt2:
            with st.container(key="forgot_pw_btn_wrap"):
                if st.button("Forgot password?", key="auth_forgot_pw_btn"):
                    st.session_state["auth_tab"] = "Forgot Password"
                    st.rerun()

    with st.container(key="primary_auth_btn_wrap"):
        submitted = st.button("Enter the Studio →", key="login_submit_btn", use_container_width=True)

    if submitted:
        if not email or not password:
            st.error("Please enter both your email and password.")
        else:
            success, msg, user = authenticate_user(email, password)
            if success and user:
                st.session_state["user"] = user
                st.session_state["current_page"] = "dashboard"
                st.success("Welcome back! Entering your Nada Studio...")
                st.rerun()
            else:
                st.error(msg)


def render_signup_form() -> None:
    """Render new user account registration form."""
    with st.form("signup_form", clear_on_submit=False, border=False):
        full_name = st.text_input("FULL NAME", placeholder="e.g. M. S. Subbulakshmi", key="signup_name").strip()
        email = st.text_input("EMAIL", placeholder="you@example.com", key="signup_email").strip()
        password = st.text_input("PASSWORD", type="password", placeholder="Minimum 6 characters", key="signup_password")

        with st.container(key="primary_auth_btn_wrap"):
            submitted = st.form_submit_button("Create My Account →", use_container_width=True)

        if submitted:
            success, msg, user = create_user(
                email=email,
                password=password,
                full_name=full_name,
            )
            if success and user:
                st.session_state["user"] = user
                st.session_state["current_page"] = "dashboard"
                st.success("Account created successfully! Welcome to SwaraSadhana.")
                st.rerun()
            else:
                st.error(msg)


def render_forgot_password_form() -> None:
    """Render password reset form."""
    with st.form("forgot_password_form", clear_on_submit=False, border=False):
        email = st.text_input("REGISTERED EMAIL", placeholder="you@example.com", key="forgot_email").strip()
        new_password = st.text_input("NEW PASSWORD", type="password", placeholder="Minimum 6 characters", key="forgot_new_password")
        confirm_password = st.text_input("CONFIRM NEW PASSWORD", type="password", placeholder="Re-enter new password", key="forgot_confirm_password")

        with st.container(key="primary_auth_btn_wrap"):
            submitted = st.form_submit_button("Update Password →", use_container_width=True)

        if submitted:
            if not email or not new_password:
                st.error("Please fill in all fields.")
            elif new_password != confirm_password:
                st.error("Passwords do not match. Please re-enter carefully.")
            elif len(new_password) < 6:
                st.error("Password must be at least 6 characters long.")
            else:
                success, msg = reset_password(email, new_password)
                if success:
                    st.success(msg)
                    st.session_state["auth_tab"] = "Login"
                    st.rerun()
                else:
                    st.error(msg)

    with st.container(key="back_login_btn_wrap"):
        if st.button("← Back to Login", key="back_to_login_btn", use_container_width=True):
            st.session_state["auth_tab"] = "Login"
            st.rerun()
