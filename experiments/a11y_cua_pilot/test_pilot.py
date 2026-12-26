"""Unit tests for the measurement-only A11y-CUA pilot script."""

import sys
from pathlib import Path

PILOT_DIR = Path(__file__).resolve().parent
if str(PILOT_DIR) not in sys.path:
    sys.path.insert(0, str(PILOT_DIR))

from run_pilot import analyze_tab, is_valid_timestamp, stratified_participant_bootstrap_median_diff  # noqa: E402


def test_timestamp_validation_rejects_booleans_and_non_finite():
    assert is_valid_timestamp(1755699939222) is True
    assert is_valid_timestamp(True) is False
    assert is_valid_timestamp(False) is False
    assert is_valid_timestamp(0) is False
    assert is_valid_timestamp(-100) is False
    assert is_valid_timestamp(float("nan")) is False
    assert is_valid_timestamp("1755699939222") is False
    assert is_valid_timestamp(None) is False


def test_analyze_tab_counts_invalid_duplicate_non_monotonic_and_zero_span():
    tab = {
        "interactions": [
            {"type": "key_press", "timestamp": 1000},
            {"type": "key_press", "timestamp": 1000},  # duplicate
            {"type": "scroll", "timestamp": 900},      # non-monotonic
            {"type": "focus", "timestamp": True},      # boolean invalid ts -> still valid DOM event
            {"type": "blur", "timestamp": 1500},
        ]
    }
    res = analyze_tab(tab)
    assert res["valid_dom_events"] == 5
    assert res["valid_ts_events"] == 4
    assert res["invalid_ts_events"] == 1
    assert res["non_monotonic_ts"] == 1
    assert res["duplicate_ts"] == 1
    # Sorted timestamps: 900, 1000, 1000, 1500 -> span = 600ms = 0.6s
    assert res["tab_span_s"] == 0.6
    assert res["iki_ms"] == [0.0]

    # Zero-span tab excluded from rate denominator
    zero_tab = {
        "interactions": [
            {"type": "scroll", "timestamp": 2000},
            {"type": "scroll", "timestamp": 2000},
        ]
    }
    z = analyze_tab(zero_tab)
    assert z["zero_or_invalid_span"] is True
    assert z["scroll_rate_hz"] is None


def test_stratified_bootstrap_deterministic():
    b_rows = {f"BLVU{i}": [{"m": 10.0 + i}] for i in range(1, 9)}
    s_rows = {f"SU{i}": [{"m": 2.0 + i}] for i in range(1, 9)}
    r1 = stratified_participant_bootstrap_median_diff(b_rows, s_rows, "m", n_boot=200, seed=42)
    r2 = stratified_participant_bootstrap_median_diff(b_rows, s_rows, "m", n_boot=200, seed=42)
    assert r1 == r2
    assert r1["diff_medians"] == 8.0
