"""Tests for Real-Time Live Swara Pitch Graph and Post-Practice Visualization."""

import math
from pathlib import Path
import numpy as np
import pytest

from reference_mapping import get_carnatic_swara_grid, CARNATIC_KATTAI_MAP
from visualization import create_pitch_contour_figure


def test_mic_recorder_component_contains_live_pitch_graph():
    """Verify components/mic_recorder/index.html contains full Live Swara Pitch Graph architecture."""
    html_path = Path(__file__).parent.parent / "components" / "mic_recorder" / "index.html"
    assert html_path.is_file(), "index.html component must exist"
    
    content = html_path.read_text(encoding="utf-8")

    # 1. Canvas and DOM elements
    assert 'id="pitchCanvas"' in content, "Must have pitchCanvas element"
    assert 'id="livePitchPanel"' in content, "Must have livePitchPanel element"
    assert 'id="pitchStatusBadge"' in content, "Must have pitchStatusBadge element"
    assert 'id="metricTarget"' in content, "Must have metricTarget element"
    assert 'id="metricDetected"' in content, "Must have metricDetected element"
    assert 'id="metricFreq"' in content, "Must have metricFreq element"
    assert 'id="metricDev"' in content, "Must have metricDev element"

    # 2. Legend items
    assert "Vocal Pitch" in content
    assert "Target Reference" in content
    assert "Unvoiced / Breath" in content
    assert "cyan" in content
    assert "gold" in content

    # 3. YIN Real-Time Pitch Detection algorithm
    assert "function detectPitchYIN(" in content, "Must implement YIN algorithm"
    assert "diffSum" in content, "Must calculate YIN difference function"
    assert "yinBuffer" in content, "Must calculate CMNDF"
    assert "betterTau" in content, "Must compute parabolic interpolation for sub-sample accuracy"

    # 4. Outlier rejection & smoothing
    assert "computeMedian(" in content, "Must implement median filtering for outlier rejection"
    assert "displayFreq" in content, "Must implement gentle visual smoothing"

    # 5. Live animation loop and canvas rendering
    assert "function liveAudioLoop(" in content, "Must have real-time audio loop"
    assert "function drawPitchGraph(" in content, "Must have pitch graph drawing function"
    assert "requestAnimationFrame" in content, "Must use requestAnimationFrame for 60fps"

    # 6. Data transmission to Streamlit
    assert "pitch_contour_data" in content, "Must transmit pitch_contour_data with WAV audio"


def test_carnatic_swara_grid_intervals_and_octaves():
    """Verify that every swara interval is mathematically calculated from shruti, not equal spacing."""
    tonic_c = 261.63
    grid = get_carnatic_swara_grid(tonic_hz=tonic_c, selected_swara="Sa", target_hz=261.63)

    swara_map = {item["id"]: item for item in grid}

    # Verify Panchamam (ratio 3/2 = 1.5): 261.63 * 1.5 = 392.445 Hz
    pa_madhya = swara_map["pa_madhya"]
    assert math.isclose(pa_madhya["frequency"], 392.45, abs_tol=0.1)
    assert pa_madhya["semitones"] == 7.0

    # Verify Shuddha Madhyamam (ratio 4/3): 261.63 * (4/3) = 348.84 Hz
    ma_madhya = swara_map["ma_madhya"]
    assert math.isclose(ma_madhya["frequency"], tonic_c * (4/3), abs_tol=0.1)

    # Verify Mandra Sa is exactly half: 130.815 Hz
    sa_mandra = swara_map["sa_mandra"]
    assert math.isclose(sa_mandra["frequency"], tonic_c * 0.5, abs_tol=0.1)

    # Verify Tara Sa is exactly double: 523.26 Hz
    sa_tara = swara_map["sa_tara"]
    assert math.isclose(sa_tara["frequency"], tonic_c * 2.0, abs_tol=0.1)

    # Intervals are NOT equally spaced: Sa to Ri (2 st) != Sa to Ma (5 st) != Sa to Pa (7 st)
    assert pa_madhya["semitones"] - ma_madhya["semitones"] == 2.0
    assert ma_madhya["semitones"] - swara_map["ga_madhya"]["semitones"] == 1.0


def test_carnatic_swara_grid_adjusts_to_shruti():
    """Verify swara grid adjusts dynamically to selected shruti (e.g. 5 Kattai G = 392 Hz)."""
    tonic_g = CARNATIC_KATTAI_MAP["5 Kattai (G)"]["frequency_hz"]
    assert math.isclose(tonic_g, 392.00, rel_tol=1e-3)

    grid = get_carnatic_swara_grid(tonic_hz=tonic_g, selected_swara="Pa", target_hz=tonic_g * 1.5)
    pa_madhya = next(item for item in grid if item["id"] == "pa_madhya")
    assert math.isclose(pa_madhya["frequency"], 392.00 * 1.5, abs_tol=0.2)
    assert pa_madhya["is_target"] is True


def test_post_practice_pitch_contour_figure_dark_theme():
    """Verify create_pitch_contour_figure produces dark theme with cyan pitch line and gold target line."""
    times = np.linspace(0, 3.0, 60)
    cents = np.zeros(60)
    # Sine wave gamaka between -10 and +10 cents
    cents = 10.0 * np.sin(2 * np.pi * times)
    cents[20:25] = np.nan  # Unvoiced segment

    fig = create_pitch_contour_figure(times, cents, target_swara_label="Sa (Shadjam)")
    assert fig is not None

    # Check 2 traces
    assert len(fig.data) == 2
    assert fig.data[0].name == "Target Shruti Pitch (0 cents)"
    assert fig.data[0].line.color == "#F59E0B"  # Gold
    assert fig.data[1].name == "Your Pitch Deviation"
    assert fig.data[1].line.color == "#00F0FF"  # Cyan
    assert fig.data[1].connectgaps is False

    # Check dark theme background
    assert fig.layout.plot_bgcolor == "#0B0F19"
    assert fig.layout.paper_bgcolor == "#0B0F19"
