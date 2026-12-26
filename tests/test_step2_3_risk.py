"""Focused unit tests for Milestone 2 Step 2.3 (7-feature schema & rule-based engine)."""

import ast
import math
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.risk.engine import RiskEvaluationInput, RuleBasedRiskEngine  # noqa: E402
from pdp.app.risk.features import CoarseTelemetrySummary  # noqa: E402

VALID_SUMMARY = {
    "vel_var": 0.42,
    "curv_ent": 1.18,
    "pause_ratio": 0.23,
    "scroll_cadence": 0.8,
    "key_int_var": 120.5,
    "evt_count": 48,
    "dwell_ms": 3400,
}


def test_valid_and_boundary_features():
    s = CoarseTelemetrySummary(**VALID_SUMMARY)
    assert s.evt_count == 48

    low = CoarseTelemetrySummary(
        vel_var=0.0,
        curv_ent=0.0,
        pause_ratio=0.0,
        scroll_cadence=0.0,
        key_int_var=0.0,
        evt_count=0,
        dwell_ms=0,
    )
    assert low.vel_var == 0.0

    high = CoarseTelemetrySummary(
        vel_var=100.0,
        curv_ent=3.0,
        pause_ratio=1.0,
        scroll_cadence=200.0,
        key_int_var=10_000_000.0,
        evt_count=10_000,
        dwell_ms=3_600_000,
    )
    assert high.dwell_ms == 3_600_000


def test_missing_unknown_raw_and_non_finite_features_rejected():
    # Missing feature must NOT silently default to 0
    missing = dict(VALID_SUMMARY)
    del missing["key_int_var"]
    with pytest.raises(ValidationError):
        CoarseTelemetrySummary(**missing)

    # Unknown / raw coordinate or keystroke arrays rejected
    for bad_key, bad_val in [
        ("coords", [[1, 2, 3]]),
        ("raw_events", [{"x": 1}]),
        ("keystrokes", [120, 140]),
        ("typed_text", "secret"),
    ]:
        payload = {**VALID_SUMMARY, bad_key: bad_val}
        with pytest.raises(ValidationError):
            CoarseTelemetrySummary(**payload)

    # NaN, +inf, -inf, out-of-range, bool-as-int rejected
    for field, bad_val in [
        ("vel_var", math.nan),
        ("curv_ent", math.inf),
        ("pause_ratio", -math.inf),
        ("pause_ratio", 1.1),
        ("vel_var", -0.01),
        ("evt_count", True),
        ("dwell_ms", -1),
    ]:
        payload = {**VALID_SUMMARY, field: bad_val}
        with pytest.raises(ValidationError):
            CoarseTelemetrySummary(**payload)


def test_deterministic_scoring_and_all_three_outcomes():
    engine = RuleBasedRiskEngine()
    human_summary = CoarseTelemetrySummary(**VALID_SUMMARY)

    # 1. ALLOW
    allow_in = RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=human_summary)
    d1 = engine.evaluate(allow_in)
    d2 = engine.evaluate(allow_in)
    assert d1 == d2  # Deterministic
    assert d1.decision == "ALLOW"
    assert d1.risk_score == 0.0
    assert d1.reason_codes == ("CLEAN_SESSION",)

    # 2. VERIFY (automated UA -> 0.50 >= 0.45)
    verify_in = RiskEvaluationInput(req_count=1, window_seconds=10.0, user_agent_automated=True)
    dv = engine.evaluate(verify_in)
    assert dv.decision == "VERIFY"
    assert dv.risk_score == 0.5
    assert "AUTOMATED_UA" in dv.reason_codes

    # 3. BLOCK (honeypot trap -> 0.85 >= 0.80)
    block_in = RiskEvaluationInput(req_count=2, window_seconds=10.0, trap_triggered=True)
    db = engine.evaluate(block_in)
    assert db.decision == "BLOCK"
    assert db.risk_score == 0.85
    assert "TRAP_TRIGGERED" in db.reason_codes


def test_instant_dwell_and_verified_discount():
    engine = RuleBasedRiskEngine()
    fast_summary = CoarseTelemetrySummary(
        vel_var=0.42,
        curv_ent=1.18,
        pause_ratio=0.0,
        scroll_cadence=0.0,
        key_int_var=0.0,
        evt_count=25,
        dwell_ms=100,
    )
    # 0.30 (instant dwell alone -> ALLOW; combined with high cadence 0.35 -> 0.65 VERIFY)
    d_fast = engine.evaluate(RiskEvaluationInput(req_count=1, window_seconds=5.0, summary=fast_summary))
    assert d_fast.decision == "ALLOW"
    assert d_fast.risk_score == 0.30
    assert d_fast.reason_codes == ("INSTANT_SUBMISSION",)

    d_fast_burst = engine.evaluate(RiskEvaluationInput(req_count=15, window_seconds=5.0, summary=fast_summary))
    assert d_fast_burst.decision == "VERIFY"
    assert d_fast_burst.risk_score == 0.65
    assert "HIGH_REQUEST_CADENCE" in d_fast_burst.reason_codes
    assert "INSTANT_SUBMISSION" in d_fast_burst.reason_codes

    # Verified discount reduces automated UA (0.50 - 0.35 = 0.15 -> ALLOW)
    d_ver = engine.evaluate(
        RiskEvaluationInput(req_count=1, window_seconds=10.0, user_agent_automated=True, verified=True)
    )
    assert d_ver.decision == "ALLOW"
    assert d_ver.risk_score == 0.15
    assert "VERIFIED_DISCOUNT" in d_ver.reason_codes


def test_input_immutability_and_framework_independence():
    s = CoarseTelemetrySummary(**VALID_SUMMARY)
    with pytest.raises(ValidationError):
        s.vel_var = 9.9  # type: ignore[misc]

    inp = RiskEvaluationInput(req_count=1, window_seconds=5.0, summary=s)
    with pytest.raises(FrozenInstanceError):
        inp.req_count = 99  # type: ignore[misc]

    # Ensure risk modules do not import fastapi, starlette, or pdp.app.store
    for mod_path in [
        REPO_ROOT / "pdp" / "app" / "risk" / "features.py",
        REPO_ROOT / "pdp" / "app" / "risk" / "engine.py",
    ]:
        tree = ast.parse(mod_path.read_text(encoding="utf-8"))
        imports = [
            node.module or ""
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        ] + [
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        ]
        for imp in imports:
            assert not imp.startswith(("fastapi", "starlette", "pdp.app.store"))


def test_keyboard_only_trackpad_scroll_and_missing_pointer_fairness():
    engine = RuleBasedRiskEngine()

    # 1. Keyboard-only legitimate user (no pointer movement, active keystrokes)
    kbd_summary = CoarseTelemetrySummary(
        vel_var=0.0,
        curv_ent=0.0,
        pause_ratio=0.35,
        scroll_cadence=0.0,
        key_int_var=145.0,
        evt_count=22,
        dwell_ms=4200,
    )
    d_kbd = engine.evaluate(RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=kbd_summary))
    assert d_kbd.decision == "ALLOW"
    assert "SYNTHETIC_ZERO_VARIANCE_POINTER" not in d_kbd.reason_codes

    # 2. Scroll-only legitimate user (no pointer movement, active scrolling)
    scroll_summary = CoarseTelemetrySummary(
        vel_var=0.0,
        curv_ent=0.0,
        pause_ratio=0.40,
        scroll_cadence=2.4,
        key_int_var=0.0,
        evt_count=16,
        dwell_ms=5000,
    )
    d_scroll = engine.evaluate(RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=scroll_summary))
    assert d_scroll.decision == "ALLOW"
    assert "SYNTHETIC_ZERO_VARIANCE_POINTER" not in d_scroll.reason_codes

    # 3. Trackpad legitimate user (lower variance than mouse, non-zero curvature)
    trackpad_summary = CoarseTelemetrySummary(
        vel_var=0.12,
        curv_ent=0.85,
        pause_ratio=0.28,
        scroll_cadence=1.1,
        key_int_var=90.0,
        evt_count=30,
        dwell_ms=3800,
    )
    d_tp = engine.evaluate(RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=trackpad_summary))
    assert d_tp.decision == "ALLOW"
    assert d_tp.risk_score == 0.0

    # 4. Missing pointer telemetry on early session (req_count < 3) must NOT be penalized
    d_missing = engine.evaluate(RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=None))
    assert d_missing.decision == "ALLOW"
    assert d_missing.risk_score == 0.0
    assert d_missing.reason_codes == ("CLEAN_SESSION",)


def test_cadence_alone_verified_weak_signals_and_honeypot_override():
    engine = RuleBasedRiskEngine()
    normal_summary = CoarseTelemetrySummary(**VALID_SUMMARY)

    # High request cadence alone (0.35 < 0.45) must NOT trigger VERIFY or BLOCK
    d_cadence = engine.evaluate(
        RiskEvaluationInput(req_count=15, window_seconds=5.0, summary=normal_summary)
    )
    assert d_cadence.decision == "ALLOW"
    assert d_cadence.risk_score == 0.35
    assert d_cadence.reason_codes == ("HIGH_REQUEST_CADENCE",)

    # Verified user with weak suspicious signals (high cadence 0.35 + high 4xx 0.25 - discount 0.35 = 0.25)
    d_ver_weak = engine.evaluate(
        RiskEvaluationInput(
            req_count=15,
            window_seconds=5.0,
            error_4xx_count=10,
            verified=True,
            summary=normal_summary,
        )
    )
    assert d_ver_weak.decision == "ALLOW"
    assert d_ver_weak.risk_score == 0.25
    assert "VERIFIED_DISCOUNT" in d_ver_weak.reason_codes

    # Honeypot interaction MUST override prior verification and trigger BLOCK
    d_trap_override = engine.evaluate(
        RiskEvaluationInput(
            req_count=2,
            window_seconds=10.0,
            verified=True,
            trap_triggered=True,
            summary=normal_summary,
        )
    )
    assert d_trap_override.decision == "BLOCK"
    assert d_trap_override.risk_score == 0.85
    assert "TRAP_TRIGGERED" in d_trap_override.reason_codes
    assert "VERIFIED_DISCOUNT" not in d_trap_override.reason_codes


def test_keyboard_only_regular_typing_zero_variance_safe():
    """Exact regression case: keyboard-only user with regular typing (key_int_var=0.0)."""
    engine = RuleBasedRiskEngine()
    kbd_regular = CoarseTelemetrySummary(
        vel_var=0.0,
        curv_ent=0.0,
        pause_ratio=0.0,
        scroll_cadence=0.0,
        key_int_var=0.0,
        evt_count=15,
        dwell_ms=3500,
    )
    d = engine.evaluate(RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=kbd_regular))
    assert d.decision == "ALLOW"
    assert d.risk_score == 0.0
    assert d.reason_codes == ("CLEAN_SESSION",)
    assert "SYNTHETIC_ZERO_VARIANCE_POINTER" not in d.reason_codes


def test_missing_pointer_evidence_never_increases_risk():
    engine = RuleBasedRiskEngine()
    with_pointer = CoarseTelemetrySummary(**VALID_SUMMARY)
    without_pointer = CoarseTelemetrySummary(
        vel_var=0.0,
        curv_ent=0.0,
        pause_ratio=0.23,
        scroll_cadence=0.8,
        key_int_var=120.5,
        evt_count=48,
        dwell_ms=3400,
    )
    d_ptr = engine.evaluate(RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=with_pointer))
    d_no_ptr = engine.evaluate(RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=without_pointer))
    assert d_no_ptr.risk_score <= d_ptr.risk_score
    assert d_no_ptr.risk_score == 0.0
