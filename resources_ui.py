"""Searchable & Filterable Carnatic Music Resources Library for SwaraSadhana.

Provides Raga Notes, Shruti-adjusted Swara Reference charts, Synthesized Audio Samples,
Practice Guides, and Learning Materials.
"""

import html
from typing import Any, Dict
import streamlit as st

from curriculum_data import RESOURCES_CATALOG, synthesize_swara_sequence_wav
from reference_mapping import CARNATIC_KATTAI_MAP, CARNATIC_SWARAS_AND_VARIANTS, calculate_target_frequency
from theme import render_page_header


def render_resources_page(user: Dict[str, Any]) -> None:
    """Render searchable and category-filterable Carnatic reference materials."""
    render_page_header(
        title="Carnatic Resources",
        subtitle="Raga notes, Just Intonation swara frequency tables, audio samples, and riyaz guides.",
        icon_key="resources",
        badge="Reference Library",
    )

    col_s, col_cat, col_sh = st.columns([1.6, 1.1, 1.1])
    with col_s:
        query = st.text_input("Search Resources", placeholder="e.g. Mohanam, Just Intonation, Breath, Tala", key="res_search").strip().lower()
    with col_cat:
        categories = ["All", "Raga Notes", "Swara Reference", "Audio Samples", "Practice Guides", "Learning Materials"]
        sel_cat = st.selectbox("Category", options=categories, index=0, key="res_category")
    with col_sh:
        kattai_keys = list(CARNATIC_KATTAI_MAP.keys())
        def_shruti = user.get("preferred_shruti", "1 Kattai (C)")
        s_idx = kattai_keys.index(def_shruti) if def_shruti in kattai_keys else 0
        sel_shruti = st.selectbox("Reference Shruti", options=kattai_keys, index=s_idx, key="res_shruti")
        tonic_hz = CARNATIC_KATTAI_MAP[sel_shruti]["frequency_hz"]

    # Live Shruti-Adjusted 12-Sthana Reference Table
    with st.expander(f"Live 12-Sthana Swara Frequency Table ({sel_shruti} — Sa = {tonic_hz:.2f} Hz)", expanded=False):
        rows_html = ""
        for base_swara in ["Sa", "Ri", "Ga", "Ma", "Pa", "Dha", "Ni"]:
            for var in CARNATIC_SWARAS_AND_VARIANTS.get(base_swara, []):
                hz = calculate_target_frequency(tonic_hz, float(var["ratio"]), octave_offset=0)
                rows_html += (
                    f'<tr style="border-bottom:1px solid #3E2F5E;">'
                    f'<td style="padding:8px 10px;color:#E9B44C;font-weight:700;">{html.escape(base_swara)}</td>'
                    f'<td style="padding:8px 10px;color:#F7F1E8;">{html.escape(str(var["name"]))}</td>'
                    f'<td style="padding:8px 10px;color:#B8AECF;">{var["ratio"]:.4f}</td>'
                    f'<td style="padding:8px 10px;color:#20D9F2;font-weight:700;">{hz:.2f} Hz</td>'
                    f'</tr>'
                )
        st.markdown(
            f"""
            <table style="width:100%;border-collapse:collapse;background:#19132D;border-radius:10px;overflow:hidden;font-size:0.88rem;">
                <thead>
                    <tr style="background:#241A3B;text-align:left;">
                        <th style="padding:9px 10px;color:#E9B44C;">Swara</th>
                        <th style="padding:9px 10px;color:#F7F1E8;">Variant</th>
                        <th style="padding:9px 10px;color:#B8AECF;">Ratio</th>
                        <th style="padding:9px 10px;color:#20D9F2;">Frequency</th>
                    </tr>
                </thead>
                <tbody>{rows_html}</tbody>
            </table>
            """,
            unsafe_allow_html=True,
        )

    filtered = [
        item for item in RESOURCES_CATALOG
        if (sel_cat == "All" or item["category"] == sel_cat)
        and (
            not query
            or query in item["title"].lower()
            or query in item["summary"].lower()
            or query in item["body"].lower()
            or query in item["category"].lower()
        )
    ]

    st.markdown(
        f"<p style='color:#B8AECF;font-size:0.88rem;margin:10px 0 14px 0;'>Showing <strong style='color:#E9B44C;'>{len(filtered)}</strong> resource items</p>",
        unsafe_allow_html=True,
    )

    if not filtered:
        st.info("No matching resources found. Try clearing your search filter.")
        return

    for item in filtered:
        rid = item["id"]
        body_formatted = html.escape(item["body"]).replace("\n", "<br/>")
        st.markdown(
            f"""
            <div style="background: #241A3B; border: 1px solid #3E2F5E; border-radius: 16px; padding: 18px 20px; margin-bottom: 10px;">
                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:6px;">
                    <h3 style="margin:0;font-size:1.15rem;color:#F7F1E8;">{html.escape(item['title'])}</h3>
                    <span style="background:#19132D;color:#A66CFF;border:1px solid #A66CFF;font-size:0.74rem;font-weight:700;padding:3px 10px;border-radius:999px;">
                        {html.escape(item['category'])}
                    </span>
                </div>
                <div style="color:#E9B44C;font-size:0.88rem;font-weight:600;margin-bottom:6px;">{html.escape(item['summary'])}</div>
                <div style="color:#B8AECF;font-size:0.90rem;line-height:1.55;">{body_formatted}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Play Audio Reference Sample", key=f"res_play_{rid}"):
            st.session_state[f"res_audio_{rid}"] = True
        if st.session_state.get(f"res_audio_{rid}", False):
            wav = synthesize_swara_sequence_wav(item["tokens"], tonic_hz=tonic_hz, note_duration=0.52)
            st.audio(wav, format="audio/wav")
