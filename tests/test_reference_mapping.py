"""Unit tests for reference mapping in Shruti Practice."""

import math
from pathlib import Path
import pytest

from reference_mapping import (
    CARNATIC_KATTAI_MAP,
    DEFAULT_OCTAVE_OFFSET,
    SwaraReference,
    calculate_cents_error,
    calculate_target_frequency,
    load_swara_references,
)


def test_target_frequency_fundamental_sa_madhya():
    """Verify target frequency for Sa (ratio 1.0) at 1 Kattai (261.63 Hz) in default Madhya register."""
    tonic_hz = 261.63
    ratio = 1.0
    target = calculate_target_frequency(tonic_hz, ratio, DEFAULT_OCTAVE_OFFSET)
    assert math.isclose(target, 261.63, rel_tol=1e-4)


def test_octave_errors_not_folded():
    """Verify that singing an octave higher is NOT folded: target remains at base register."""
    tonic_hz = 261.63
    ratio = 1.0
    target = calculate_target_frequency(tonic_hz, ratio, DEFAULT_OCTAVE_OFFSET)
    
    # User sings at 523.26 Hz (one octave higher)
    measured_hz = 523.26
    cents = calculate_cents_error(measured_hz, target)
    assert math.isclose(cents, 1200.0, rel_tol=1e-3)


def test_cents_error_zero_for_exact_match():
    """Verify 0.0 cents error when measured pitch equals target pitch."""
    target_hz = 261.63
    cents = calculate_cents_error(261.63, target_hz)
    assert math.isclose(cents, 0.0, abs_tol=1e-5)


def test_cents_error_octave_up_is_plus_1200():
    """Verify +1200.0 cents error when measured pitch is twice the target."""
    cents = calculate_cents_error(440.0, 220.0)
    assert math.isclose(cents, 1200.0, abs_tol=1e-5)


def test_cents_error_octave_down_is_minus_1200():
    """Verify -1200.0 cents error when measured pitch is half the target."""
    cents = calculate_cents_error(220.0, 440.0)
    assert math.isclose(cents, -1200.0, abs_tol=1e-5)


def test_cents_error_invalid_inputs():
    """Verify ValueError is raised when non-positive frequencies are passed."""
    with pytest.raises(ValueError):
        calculate_cents_error(0.0, 261.63)
    with pytest.raises(ValueError):
        calculate_cents_error(-100.0, 261.63)
    with pytest.raises(ValueError):
        calculate_cents_error(261.63, 0.0)


def test_calculate_target_frequency_invalid_inputs():
    """Verify ValueError is raised for invalid non-positive tonic or ratio."""
    with pytest.raises(ValueError):
        calculate_target_frequency(0.0, 1.0)
    with pytest.raises(ValueError):
        calculate_target_frequency(261.63, -1.0)


def test_load_swara_references():
    """Verify loading from real data/swara_references.csv file."""
    csv_path = Path(__file__).parent.parent / "data" / "swara_references.csv"
    refs = load_swara_references(csv_path)
    assert len(refs) > 0
    sa_ref = next(r for r in refs if r.reference_id == "S_madhya")
    assert sa_ref.ratio_to_tonic == 1.0
    assert sa_ref.is_available_for_analysis is True


def test_target_frequency_varies_with_shruti():
    """Verify target frequency for Sa scales with selected shruti (not fixed)."""
    # 1 Kattai (C)
    tonic_c = CARNATIC_KATTAI_MAP["1 Kattai (C)"]["frequency_hz"]
    target_c = calculate_target_frequency(tonic_c, 1.0, 0)
    assert math.isclose(target_c, 261.63, rel_tol=1e-4)

    # 2 Kattai (D)
    tonic_d = CARNATIC_KATTAI_MAP["2 Kattai (D)"]["frequency_hz"]
    target_d = calculate_target_frequency(tonic_d, 1.0, 0)
    assert math.isclose(target_d, 293.66, rel_tol=1e-4)

    # 5 Kattai (G)
    tonic_g = CARNATIC_KATTAI_MAP["5 Kattai (G)"]["frequency_hz"]
    target_g = calculate_target_frequency(tonic_g, 1.0, 0)
    assert math.isclose(target_g, 392.00, rel_tol=1e-4)

    assert target_c != target_d
    assert target_d != target_g


def test_target_frequency_swara_variants():
    """Verify target calculation for different Carnatic swara variants."""
    tonic_c = 261.63

    # R1 (Shuddha Ri: 16/15)
    r1_target = calculate_target_frequency(tonic_c, 16 / 15, 0)
    assert math.isclose(r1_target, 261.63 * (16 / 15), rel_tol=1e-4)

    # R2 (Chatushruti Ri: 9/8)
    r2_target = calculate_target_frequency(tonic_c, 9 / 8, 0)
    assert math.isclose(r2_target, 261.63 * 1.125, rel_tol=1e-4)

    # Pa (Panchamam: 3/2)
    pa_target = calculate_target_frequency(tonic_c, 1.5, 0)
    assert math.isclose(pa_target, 392.445, rel_tol=1e-4)


def test_target_frequency_octaves():
    """Verify octave offsets double (Tara) or halve (Mandra) target frequencies."""
    tonic_c = 261.63
    madhya = calculate_target_frequency(tonic_c, 1.0, 0)
    mandra = calculate_target_frequency(tonic_c, 1.0, -1)
    tara = calculate_target_frequency(tonic_c, 1.0, 1)

    assert math.isclose(mandra, madhya / 2.0, rel_tol=1e-4)
    assert math.isclose(tara, madhya * 2.0, rel_tol=1e-4)


def test_cents_difference_user_voice_vs_target_example():
    """Verify Requirement 5 exact example: Target Sa 261.63 Hz, Voice 263.14 Hz -> ~+10 cents."""
    target_hz = 261.63
    voice_hz = 263.14
    cents = calculate_cents_error(voice_hz, target_hz)
    assert math.isclose(cents, 9.97, abs_tol=0.1)  # approximately +10 cents


def test_get_carnatic_swara_grid_all_three_octaves():
    """Verify swara grid spans Mandra, Madhya, and Tara Sthayis across all 7 swaras."""
    from reference_mapping import get_carnatic_swara_grid
    grid = get_carnatic_swara_grid(tonic_hz=261.63, selected_swara="Sa", target_hz=261.63)

    assert len(grid) == 21
    octaves = {item["octave"] for item in grid}
    assert octaves == {"mandra", "madhya", "tara"}

    # Sa in all 3 octaves
    sa_items = [item for item in grid if item["swara"] == "Sa"]
    assert len(sa_items) == 3

    mandra_sa = next(s for s in sa_items if s["octave"] == "mandra")
    madhya_sa = next(s for s in sa_items if s["octave"] == "madhya")
    tara_sa = next(s for s in sa_items if s["octave"] == "tara")

    assert math.isclose(mandra_sa["frequency"], 261.63 * 0.5, abs_tol=0.1)
    assert math.isclose(madhya_sa["frequency"], 261.63, abs_tol=0.1)
    assert math.isclose(tara_sa["frequency"], 261.63 * 2.0, abs_tol=0.1)

    # Highlighted target swara
    assert madhya_sa["is_target"] is True
    assert mandra_sa["is_target"] is False


def test_get_carnatic_swara_grid_variant_and_target_highlight():
    """Verify custom swara variant and target highlighting for Panchamam."""
    from reference_mapping import get_carnatic_swara_grid
    grid = get_carnatic_swara_grid(
        tonic_hz=261.63,
        selected_swara="Pa",
        selected_variant_name="Panchamam (P)",
        target_hz=392.45,
    )
    targets = [item for item in grid if item["is_target"]]
    assert len(targets) == 1
    assert targets[0]["swara"] == "Pa"
    assert targets[0]["octave"] == "madhya"
    assert math.isclose(targets[0]["frequency"], 392.45, abs_tol=0.5)


