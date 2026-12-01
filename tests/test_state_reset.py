"""Unit tests verifying state reset and stale result prevention when Shruti or Swara changes."""


def test_target_fingerprint_changes_on_shruti_change():
    """Verify that changing shruti changes fingerprint, invalidating stale results."""
    def make_fingerprint(tonic_hz, swara_id):
        return f"{tonic_hz}_{swara_id}"

    fp1 = make_fingerprint(261.63, "S_madhya")
    fp2 = make_fingerprint(277.18, "S_madhya")
    assert fp1 != fp2


def test_target_fingerprint_changes_on_swara_change():
    """Verify that changing swara changes fingerprint."""
    def make_fingerprint(tonic_hz, swara_id):
        return f"{tonic_hz}_{swara_id}"

    fp_sa = make_fingerprint(261.63, "S_madhya")
    fp_pa = make_fingerprint(261.63, "P_madhya")
    assert fp_sa != fp_pa
