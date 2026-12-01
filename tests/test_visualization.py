"""Unit tests for visualization module in Shruti Practice."""

import numpy as np
import pytest

from visualization import create_pitch_contour_figure, create_popup_pitch_figure


def test_create_pitch_contour_figure_valid():
    """Verify figure creation with valid cents contour."""
    times = np.linspace(0, 1.5, 30)
    cents = np.full(30, 12.0)
    cents[5:10] = np.nan  # Include unvoiced gap
    
    fig = create_pitch_contour_figure(times, cents, "Sa (Shadjam)")
    assert fig is not None
    assert len(fig.data) == 2  # Target line + contour trace
    assert fig.data[0].name == "Target Shruti Pitch (0 cents)"
    assert fig.data[1].name == "Your Pitch Deviation"
    assert fig.data[1].connectgaps is False


def test_create_pitch_contour_figure_all_nan():
    """Verify returns None when all values are NaN."""
    times = np.linspace(0, 1.0, 20)
    cents = np.full(20, np.nan)
    fig = create_pitch_contour_figure(times, cents)
    assert fig is None


def test_create_popup_pitch_figure_dark_navy_and_swara_labels():
    """Verify popup pitch figure has dark navy background, Target Swara gold line, Your Voice cyan line, and swara labels."""
    times = np.linspace(0, 3.0, 40)
    cents = np.linspace(-35.0, 18.0, 40)
    cents[15:20] = np.nan

    fig = create_popup_pitch_figure(
        timestamps_seconds=times,
        cents_contour=cents,
        target_swara_label="Sa (Shadjam)",
        target_hz=261.63,
        tonic_hz=261.63,
    )
    assert fig is not None
    assert fig.layout.plot_bgcolor == "#090D1C"
    assert fig.layout.paper_bgcolor == "#090D1C"
    assert len(fig.data) == 2
    assert fig.data[0].name == "Target Swara"
    assert fig.data[0].line.color == "#D6B45E"
    assert fig.data[1].name == "Your Voice"
    assert fig.data[1].line.color == "#20C9DF"
    assert fig.data[1].connectgaps is False
    tick_texts = list(fig.layout.yaxis.ticktext)
    assert any("Sa (Target)" in t for t in tick_texts)
