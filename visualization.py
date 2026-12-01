"""Visualization module for Carnatic Shruti Practice.

Generates an interactive Plotly pitch contour graph displaying cents deviation
relative to the target swara pitch over time.
Preserves NaNs across unvoiced intervals so no false pitch interpolation is rendered.
"""

from typing import List, Optional, Tuple
import math
import numpy as np
import plotly.graph_objects as go

from reference_mapping import get_carnatic_swara_grid


def create_pitch_contour_figure(
    timestamps_seconds: np.ndarray,
    cents_contour: np.ndarray,
    target_swara_label: str = "Sa (Shadjam)",
) -> Optional[go.Figure]:
    """Create a polished Plotly pitch contour graph.
    
    Args:
        timestamps_seconds: 1D array of time offsets for each frame.
        cents_contour: 1D array of signed cents errors (NaN for unvoiced/silence).
        target_swara_label: Descriptive label of the target swara.
        
    Returns:
        Plotly Figure object, or None if no valid pitch data exists.
    """
    valid_indices = ~np.isnan(cents_contour)
    if not np.any(valid_indices) or len(timestamps_seconds) == 0:
        return None

    times = timestamps_seconds
    cents = cents_contour

    fig = go.Figure()

    # Target 0-cents reference line (Gold, matching live graph)
    fig.add_trace(
        go.Scatter(
            x=[times[0], times[-1]],
            y=[0, 0],
            mode="lines",
            name="Target Shruti Pitch (0 cents)",
            line=dict(color="#F59E0B", width=2.5, dash="dash"),
            hoverinfo="skip",
        )
    )

    # Pitch contour trace with visual gaps for unvoiced intervals (Cyan, matching live graph)
    fig.add_trace(
        go.Scatter(
            x=times,
            y=cents,
            mode="lines+markers",
            name="Your Pitch Deviation",
            line=dict(color="#00F0FF", width=2.5),
            marker=dict(size=4, color="#00F0FF"),
            hovertemplate="Time: %{x:.2f}s<br>Deviation: %{y:+.1f} cents<extra></extra>",
            connectgaps=False,  # Essential: no false interpolation across silence
        )
    )

    # Calculate symmetric Y-axis bounds centered at 0 cents
    max_abs_cents = float(np.nanmax(np.abs(cents[valid_indices])))
    y_max = max(60.0, max_abs_cents * 1.25)
    y_max = min(y_max, 1400.0)  # Bound to 1400 cents to comfortably accommodate octave errors

    # In-Tune threshold guide lines (+/- 15 cents)
    fig.add_hrect(
        y0=-15.0,
        y1=15.0,
        fillcolor="rgba(16, 185, 129, 0.08)",
        line=dict(color="rgba(16, 185, 129, 0.3)", width=1, dash="dot"),
        annotation_text="In Tune (±15c)",
        annotation_position="top right",
        annotation=dict(font_size=10, font_color="#34D399"),
    )

    fig.update_layout(
        margin=dict(l=48, r=24, t=28, b=40),
        height=300,
        plot_bgcolor="#0B0F19",
        paper_bgcolor="#0B0F19",
        xaxis=dict(
            title="Time (seconds)",
            gridcolor="#1E293B",
            zeroline=False,
            color="#94A3B8",
            title_font=dict(color="#94A3B8", size=12),
        ),
        yaxis=dict(
            title="Deviation from Target (cents)",
            range=[-y_max, y_max],
            gridcolor="#1E293B",
            zeroline=True,
            zerolinecolor="#F59E0B",
            zerolinewidth=1,
            color="#94A3B8",
            title_font=dict(color="#94A3B8", size=12),
        ),
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.04,
            xanchor="right",
            x=1,
            font=dict(color="#E2E8F0", size=11),
            bgcolor="rgba(11, 15, 25, 0.8)",
        ),
        font=dict(family="-apple-system, BlinkMacSystemFont, sans-serif", size=12, color="#E2E8F0"),
    )

    return fig


def create_popup_pitch_figure(
    timestamps_seconds: np.ndarray,
    cents_contour: np.ndarray,
    target_swara_label: str = "Sa (Shadjam)",
    target_hz: float = 0.0,
    tonic_hz: float = 0.0,
) -> Optional[go.Figure]:
    """Create the completed pitch graph for the Swara Analysis Result popup.

    Features a dark navy canvas, cyan user vocal pitch contour (preserving gamakas
    and unvoiced gaps), gold horizontal target swara line, time X-axis, musical
    swara labels + sharp/flat indicators on the Y-axis, and a clean legend.
    """
    valid_indices = ~np.isnan(cents_contour)
    if not np.any(valid_indices) or len(timestamps_seconds) == 0:
        return None

    times = np.asarray(timestamps_seconds, dtype=float)
    cents = np.asarray(cents_contour, dtype=float)
    target_short = target_swara_label.split("(")[0].replace("Auto-Detected:", "").strip() or "Target"

    max_abs_cents = float(np.nanmax(np.abs(cents[valid_indices])))
    y_max = min(1400.0, max(125.0, max_abs_cents * 1.25))

    fig = go.Figure()

    # In-tune band (±15 cents)
    fig.add_hrect(
        y0=-15.0,
        y1=15.0,
        fillcolor="rgba(32, 201, 223, 0.07)",
        line=dict(color="rgba(32, 201, 223, 0.22)", width=1, dash="dot"),
    )

    # Musical swara reference lines & Y-axis ticks
    tick_pairs: List[Tuple[float, str]] = [(0.0, f"{target_short} (Target)")]
    swara_lines: List[Tuple[float, str]] = []

    if tonic_hz > 0 and target_hz > 0:
        try:
            grid = get_carnatic_swara_grid(tonic_hz=tonic_hz, selected_swara=target_short, target_hz=target_hz)
            for item in grid:
                freq = float(item["frequency"])
                if freq <= 0:
                    continue
                offset_c = 1200.0 * math.log2(freq / target_hz)
                if abs(offset_c) <= y_max * 0.96 and abs(offset_c) >= 45.0:
                    sym = str(item["symbol"])
                    swara_lines.append((offset_c, sym))
        except Exception:
            pass

    # Add subtle horizontal lines for nearby Carnatic swaras
    for offset_c, sym in swara_lines:
        fig.add_hline(
            y=offset_c,
            line=dict(color="rgba(209, 213, 229, 0.28)", width=1, dash="dot"),
        )
        sign_str = f"+{offset_c:.0f}c" if offset_c > 0 else f"{offset_c:.0f}c"
        tick_pairs.append((offset_c, f"{sym} ({sign_str})"))

    # Add clear Sharp / Flat deviation ticks if zoomed close enough
    if y_max <= 220.0:
        for dev in (-50.0, 50.0):
            if abs(dev) <= y_max * 0.92 and all(abs(dev - existing_c) >= 28.0 for existing_c, _ in tick_pairs):
                label = f"+{int(dev)}c Sharp" if dev > 0 else f"{int(dev)}c Flat"
                tick_pairs.append((dev, label))

    tick_pairs.sort(key=lambda pair: pair[0])
    tickvals = [p[0] for p in tick_pairs]
    ticktext = [p[1] for p in tick_pairs]

    # Gold horizontal line showing Target Swara (0 cents)
    fig.add_trace(
        go.Scatter(
            x=[float(times[0]), float(times[-1])],
            y=[0.0, 0.0],
            mode="lines",
            name="Target Swara",
            line=dict(color="#D6B45E", width=2.5, dash="dash"),
            hovertemplate=f"Target Swara ({target_short}): 0.0 cents<extra></extra>",
        )
    )

    # Cyan line showing user's detected vocal pitch (preserving gamaka and unvoiced gaps)
    hover_labels = [
        "On Pitch" if (not np.isnan(c) and abs(c) <= 15.0)
        else ("Sharp" if (not np.isnan(c) and c > 15.0) else "Flat")
        for c in cents
    ]
    fig.add_trace(
        go.Scatter(
            x=times,
            y=cents,
            mode="lines",
            name="Your Voice",
            line=dict(color="#20C9DF", width=2.8),
            customdata=hover_labels,
            hovertemplate="Time: %{x:.2f}s<br>Pitch: %{y:+.1f} cents (%{customdata})<extra></extra>",
            connectgaps=False,
        )
    )

    # Subtle Sharp / Flat corner indicators inside plot
    fig.add_annotation(
        x=0.99, y=0.96, xref="paper", yref="paper",
        text="▲ Sharp (+)", showarrow=False,
        font=dict(size=11.5, color="#FFD477"), xanchor="right", yanchor="top",
    )
    fig.add_annotation(
        x=0.99, y=0.04, xref="paper", yref="paper",
        text="▼ Flat (-)", showarrow=False,
        font=dict(size=11.5, color="#20D9F2"), xanchor="right", yanchor="bottom",
    )

    fig.update_layout(
        margin=dict(l=84, r=18, t=18, b=46),
        height=285,
        plot_bgcolor="#090D1C",
        paper_bgcolor="#090D1C",
        xaxis=dict(
            title="Time (seconds)",
            gridcolor="rgba(209, 213, 229, 0.16)",
            zeroline=False,
            color="#FFFFFF",
            title_font=dict(color="#D1D5E5", size=12.5),
            tickfont=dict(size=12, color="#FFFFFF"),
        ),
        yaxis=dict(
            title="Musical Pitch (Swara / Cents)",
            range=[-y_max, y_max],
            tickmode="array",
            tickvals=tickvals,
            ticktext=ticktext,
            gridcolor="rgba(209, 213, 229, 0.16)",
            zeroline=False,
            color="#FFFFFF",
            title_font=dict(color="#D1D5E5", size=12.5),
            tickfont=dict(size=12, color="#FFFFFF"),
        ),
        showlegend=False,
        font=dict(family="'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif", size=12, color="#FFFFFF"),
    )

    return fig


def create_waveform_figure(
    audio_mono: np.ndarray,
    sample_rate: int,
) -> Optional[go.Figure]:
    """Create a dark-themed time-domain vocal waveform figure from actual recorded audio."""
    if audio_mono is None or len(audio_mono) == 0 or sample_rate <= 0:
        return None

    samples = np.asarray(audio_mono, dtype=float)
    # Downsample gracefully for responsive interactive rendering while preserving envelope peaks
    max_points = 1200
    if len(samples) > max_points:
        step = max(1, len(samples) // max_points)
        trimmed = samples[: (len(samples) // step) * step].reshape(-1, step)
        mins = trimmed.min(axis=1)
        maxs = trimmed.max(axis=1)
        t_step = np.linspace(0.0, len(samples) / float(sample_rate), len(mins))
        times = np.concatenate([t_step, t_step[::-1]])
        amp = np.concatenate([maxs, mins[::-1]])
        fig = go.Figure(
            go.Scatter(
                x=times,
                y=amp,
                fill="toself",
                fillcolor="rgba(166, 108, 255, 0.35)",
                line=dict(color="#A66CFF", width=1.2),
                name="Vocal Waveform",
                hovertemplate="Time: %{x:.2f}s<br>Amplitude: %{y:+.3f}<extra></extra>",
            )
        )
    else:
        times = np.linspace(0.0, len(samples) / float(sample_rate), len(samples))
        fig = go.Figure(
            go.Scatter(
                x=times,
                y=samples,
                mode="lines",
                line=dict(color="#A66CFF", width=1.5),
                name="Vocal Waveform",
                hovertemplate="Time: %{x:.2f}s<br>Amplitude: %{y:+.3f}<extra></extra>",
            )
        )

    fig.update_layout(
        margin=dict(l=52, r=18, t=14, b=40),
        height=200,
        plot_bgcolor="#100B20",
        paper_bgcolor="#100B20",
        xaxis=dict(
            title="Time (seconds)",
            gridcolor="rgba(184, 174, 207, 0.14)",
            zeroline=False,
            color="#F7F1E8",
            title_font=dict(color="#B8AECF", size=11.5),
        ),
        yaxis=dict(
            title="Amplitude",
            range=[-1.05, 1.05],
            gridcolor="rgba(184, 174, 207, 0.14)",
            zeroline=True,
            zerolinecolor="rgba(233, 180, 76, 0.45)",
            color="#F7F1E8",
            title_font=dict(color="#B8AECF", size=11.5),
        ),
        showlegend=False,
        font=dict(family="'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif", size=11, color="#F7F1E8"),
    )
    return fig
