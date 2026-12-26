"""Step 3.7.1: GET Policy & Signal Independence Validation (15-Scenario Offline Simulation).

Compares S1 (Baseline), S2 (Method-aware), S3 (Missing-telemetry-neutral GET),
S4 (Rolling-window cadence), and S5 (Correlation-aware + shadow abstention)
across 15 fair benchmark scenarios (N=10 sessions each = 150 sessions total),
plus an explicit verification that identical detector-visible inputs produce
identical outcomes (zero label leakage).
"""

import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class SimSession:
    """Detector-visible session trace (no scenario label or ground truth used by scorer)."""
    session_id: str
    method: str  # "GET" or "POST"
    req_timestamps: tuple[float, ...]  # monotonic seconds from session start
    user_agent_automated: bool
    telemetry_status: str  # "pending", "received", "rejected_invalid"
    dwell_ms: int | None
    evt_count: int | None
    vel_var: float | None = None
    curv_ent: float | None = None
    trap_triggered: bool = False
    verified: bool = False
    error_4xx_count: int = 0


@dataclass(frozen=True)
class ScenarioSpec:
    name: str
    ground_truth: str  # "bot" or "legit" (for evaluation ONLY, never passed to scorer)
    tier_or_modality: str
    sessions: tuple[SimSession, ...]


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def evaluate_request(
    strategy: str,
    sess: SimSession,
    req_idx: int,
) -> tuple[str, float, list[str], bool]:
    """Evaluate a single request using ONLY detector-visible fields."""
    req_count = req_idx + 1
    t_now = sess.req_timestamps[req_idx]
    window_sec = max(t_now - sess.req_timestamps[0], 1.0)
    cum_rps = req_count / window_sec

    # Telemetry is only visible once submitted (on last request if received/rejected_invalid)
    has_summary = (
        sess.telemetry_status == "received"
        and sess.dwell_ms is not None
        and sess.evt_count is not None
        and req_idx == len(sess.req_timestamps) - 1
    )

    # Rolling 10s window cadence for S4
    rolling_window_s = 10.0
    in_roll = [t for t in sess.req_timestamps[: req_idx + 1] if (t_now - t) <= rolling_window_s]
    roll_count = len(in_roll)
    roll_span = max(t_now - in_roll[0], 1.0) if in_roll else 1.0
    roll_rps = roll_count / roll_span

    score = 0.0
    reasons: list[str] = []
    shadow = False

    if sess.trap_triggered:
        score += 0.85
        reasons.append("TRAP_TRIGGERED")

    if sess.user_agent_automated:
        score += 0.50
        reasons.append("AUTOMATED_UA")

    is_get = sess.method == "GET"

    if strategy == "S1_baseline":
        if cum_rps > 2.0:
            score += 0.35
            reasons.append("HIGH_REQUEST_CADENCE")
        if not has_summary and req_count >= 3:
            score += 0.20
            reasons.append("NO_BEHAVIOURAL_TELEMETRY")
        if has_summary and sess.evt_count >= 1 and sess.dwell_ms < 300:
            score += 0.30
            reasons.append("INSTANT_SUBMISSION")

    elif strategy == "S2_method_aware":
        if cum_rps > 2.0:
            score += 0.35
            reasons.append("HIGH_REQUEST_CADENCE")
        # Neutralize NO_BEHAVIOURAL_TELEMETRY on GET; preserve on POST
        if not is_get and not has_summary and req_count >= 3:
            score += 0.20
            reasons.append("NO_BEHAVIOURAL_TELEMETRY")
        if has_summary and sess.evt_count >= 1 and sess.dwell_ms < 300:
            score += 0.30
            reasons.append("INSTANT_SUBMISSION")

    elif strategy == "S3_missing_tel_neutral_get":
        # Missing telemetry alone never increases GET risk; higher GET cadence (>5 rps) still flags
        if is_get:
            if cum_rps > 5.0 and req_count >= 5:
                score += 0.45
                reasons.append("EXTREME_GET_CADENCE")
            elif cum_rps > 2.0:
                score += 0.35
                reasons.append("HIGH_REQUEST_CADENCE")
        else:
            if cum_rps > 2.0:
                score += 0.35
                reasons.append("HIGH_REQUEST_CADENCE")
            if not has_summary and req_count >= 3:
                score += 0.20
                reasons.append("NO_BEHAVIOURAL_TELEMETRY")
        if has_summary and sess.evt_count >= 1 and sess.dwell_ms < 300:
            score += 0.30
            reasons.append("INSTANT_SUBMISSION")

    elif strategy == "S4_rolling_window_cadence":
        # Bounded 10s rolling window; require >= 6 samples on GET before cadence triggers
        # so 5-tab human navigation does not false-trigger, while sustained >=6 GET scrapers do.
        if is_get:
            if roll_count >= 6 and roll_rps > 2.0:
                score += 0.45
                reasons.append("ROLLING_GET_BURST_CADENCE")
        else:
            if roll_count >= 3 and roll_rps > 2.0:
                score += 0.35
                reasons.append("ROLLING_POST_CADENCE")
            if not has_summary and req_count >= 3:
                score += 0.20
                reasons.append("NO_BEHAVIOURAL_TELEMETRY")
        if has_summary and sess.evt_count >= 1 and sess.dwell_ms < 300:
            score += 0.30
            reasons.append("INSTANT_SUBMISSION")

    elif strategy == "S5_correlation_aware_shadow":
        # Avoid double-counting HIGH_REQUEST_CADENCE + NO_BEHAVIOURAL_TELEMETRY on GET.
        # Single weak signal on GET -> abstain to ALLOW with shadow_flag=True unless
        # corroborated by automated UA, trap, or sustained >= 8 GET requests in rolling window.
        if is_get:
            if roll_count >= 8 and roll_rps > 2.0:
                score += 0.45
                reasons.append("SUSTAINED_GET_SCRAPE_CADENCE")
            elif cum_rps > 2.0:
                score += 0.35
                reasons.append("HIGH_REQUEST_CADENCE_SHADOW")
                shadow = True
            if not has_summary and req_count >= 3 and not sess.user_agent_automated:
                shadow = True
                reasons.append("NO_TELEMETRY_OBSERVED_NEUTRAL")
        else:
            if cum_rps > 2.0:
                score += 0.35
                reasons.append("HIGH_REQUEST_CADENCE")
            if not has_summary and req_count >= 3:
                score += 0.20
                reasons.append("NO_BEHAVIOURAL_TELEMETRY")
        if has_summary and sess.evt_count >= 1 and sess.dwell_ms < 300:
            score += 0.30
            reasons.append("INSTANT_SUBMISSION")

    if sess.verified and not sess.trap_triggered:
        score -= 0.35
        reasons.append("VERIFIED_DISCOUNT")

    score = round(min(1.0, max(0.0, score)), 4)
    if score >= 0.80:
        return "BLOCK", score, reasons, shadow
    if score >= 0.45:
        return "VERIFY", score, reasons, shadow
    return "ALLOW", score, reasons, shadow


def evaluate_session(strategy: str, sess: SimSession) -> tuple[str, bool]:
    decisions = []
    any_shadow = False
    for idx in range(len(sess.req_timestamps)):
        dec, _sc, _rs, sh = evaluate_request(strategy, sess, idx)
        decisions.append(dec)
        any_shadow = any_shadow or sh
    if "BLOCK" in decisions:
        return "BLOCK", any_shadow
    if "VERIFY" in decisions:
        return "VERIFY", any_shadow
    return "ALLOW", any_shadow


def build_15_scenarios() -> list[ScenarioSpec]:
    def make_batch(prefix: str, **kwargs) -> tuple[SimSession, ...]:
        return tuple(SimSession(session_id=f"{prefix}_{i}", **kwargs) for i in range(10))

    return [
        # 1. Legitimate slow GET browsing (2 GETs over 3s)
        ScenarioSpec("01_legit_slow_get", "legit", "modality_get_slow",
                     make_batch("s01", method="GET", req_timestamps=(0.0, 3.0),
                                user_agent_automated=False, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 2. Legitimate 5-request rapid navigation (5 GETs in 2.4s)
        ScenarioSpec("02_legit_rapid_5get", "legit", "modality_get_burst",
                     make_batch("s02", method="GET", req_timestamps=(0.0, 0.55, 1.1, 1.7, 2.3),
                                user_agent_automated=False, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 3. Legitimate sustained browsing (8 GETs over 16s = 0.5 rps, periodic telemetry received)
        ScenarioSpec("03_legit_sustained_get", "legit", "modality_get_sustained",
                     make_batch("s03", method="GET", req_timestamps=(0.0, 2.0, 4.2, 6.5, 8.8, 11.0, 13.5, 16.0),
                                user_agent_automated=False, telemetry_status="received", dwell_ms=16000, evt_count=42)),
        # 4. GET-only low-rate scraper (8 GETs over 16s, automated UA or no telemetry)
        ScenarioSpec("04_bot_get_low_rate_scraper", "bot", "tier1_get_low",
                     make_batch("s04", method="GET", req_timestamps=(0.0, 2.2, 4.4, 6.6, 8.8, 11.0, 13.2, 15.4),
                                user_agent_automated=True, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 5. GET-only high-rate scraper (10 GETs in 1.8s, stealth Chrome UA, no telemetry)
        ScenarioSpec("05_bot_get_high_rate_scraper", "bot", "tier3_get_high",
                     make_batch("s05", method="GET", req_timestamps=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8),
                                user_agent_automated=False, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 6. POST automation (4 rapid POSTs in 0.8s, automated UA, no telemetry)
        ScenarioSpec("06_bot_post_automation", "bot", "tier1_post_auto",
                     make_batch("s06", method="POST", req_timestamps=(0.0, 0.25, 0.5, 0.75),
                                user_agent_automated=True, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 7. Slow partial-stealth automation (2 requests, Chrome UA, synthetic telemetry >=300ms)
        ScenarioSpec("07_bot_slow_partial_stealth", "bot", "tier3_slow_stealth",
                     make_batch("s07", method="POST", req_timestamps=(0.0, 1.7),
                                user_agent_automated=False, telemetry_status="received", dwell_ms=1700, evt_count=22, vel_var=0.0, curv_ent=0.0)),
        # 8. Burst partial-stealth automation (5 rapid GETs in 2.3s — identical inputs to #2!)
        ScenarioSpec("08_bot_burst_partial_stealth", "bot", "tier3_burst_stealth",
                     make_batch("s08", method="GET", req_timestamps=(0.0, 0.55, 1.1, 1.7, 2.3),
                                user_agent_automated=False, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 9. Keyboard-only legitimate browsing (2 requests, vel_var=0, curv_ent=0, dwell=1900ms)
        ScenarioSpec("09_legit_keyboard_only", "legit", "modality_keyboard_only",
                     make_batch("s09", method="POST", req_timestamps=(0.0, 1.9),
                                user_agent_automated=False, telemetry_status="received", dwell_ms=1900, evt_count=25, vel_var=0.0, curv_ent=0.0)),
        # 10. Scroll-only legitimate browsing (2 GETs, dwell=1200ms)
        ScenarioSpec("10_legit_scroll_only", "legit", "modality_scroll_only",
                     make_batch("s10", method="GET", req_timestamps=(0.0, 1.2),
                                user_agent_automated=False, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 11. Mouse + keyboard legitimate browsing (2 requests, dwell=1800ms)
        ScenarioSpec("11_legit_mouse_keyboard", "legit", "modality_mouse_kbd",
                     make_batch("s11", method="POST", req_timestamps=(0.0, 1.8),
                                user_agent_automated=False, telemetry_status="received", dwell_ms=1800, evt_count=35, vel_var=0.45, curv_ent=1.2)),
        # 12. Autofill / rapid form submission (2 requests, dwell=220ms < 300ms)
        ScenarioSpec("12_legit_autofill_rapid", "legit", "modality_autofill",
                     make_batch("s12", method="POST", req_timestamps=(0.0, 0.8),
                                user_agent_automated=False, telemetry_status="received", dwell_ms=220, evt_count=4, vel_var=0.0, curv_ent=0.0)),
        # 13. Delayed telemetry (3 GETs over 4.5s, telemetry still pending until 5s flush)
        ScenarioSpec("13_legit_delayed_telemetry", "legit", "modality_delayed_tel",
                     make_batch("s13", method="GET", req_timestamps=(0.0, 1.8, 3.6),
                                user_agent_automated=False, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 14. Missing telemetry (3 GETs over 6s, JS disabled / blocked collector)
        ScenarioSpec("14_legit_missing_telemetry", "legit", "modality_no_js",
                     make_batch("s14", method="GET", req_timestamps=(0.0, 2.5, 5.0),
                                user_agent_automated=False, telemetry_status="pending", dwell_ms=None, evt_count=None)),
        # 15. Invalid telemetry (3 GETs over 6s, telemetry rejected_invalid)
        ScenarioSpec("15_legit_invalid_telemetry", "legit", "modality_invalid_tel",
                     make_batch("s15", method="GET", req_timestamps=(0.0, 2.5, 5.0),
                                user_agent_automated=False, telemetry_status="rejected_invalid", dwell_ms=None, evt_count=None)),
    ]


def summarize(strategy: str, scenarios: list[ScenarioSpec]) -> dict:
    per_scenario = {}
    all_rows = []
    for sc in scenarios:
        c = Counter()
        sh_cnt = 0
        for s in sc.sessions:
            dec, sh = evaluate_session(strategy, s)
            c[dec] += 1
            if sh:
                sh_cnt += 1
            all_rows.append((sc.ground_truth, dec))
        n = len(sc.sessions)
        per_scenario[sc.name] = {
            "ground_truth": sc.ground_truth,
            "n": n,
            "ALLOW": c["ALLOW"],
            "VERIFY": c["VERIFY"],
            "BLOCK": c["BLOCK"],
            "shadow_flagged": sh_cnt,
            "verify_rate": round(c["VERIFY"] / n, 4),
            "verify_ci": wilson_ci(c["VERIFY"], n),
            "block_rate": round(c["BLOCK"] / n, 4),
            "block_ci": wilson_ci(c["BLOCK"], n),
        }

    bots = [r for r in all_rows if r[0] == "bot"]
    legits = [r for r in all_rows if r[0] == "legit"]
    nb, nl = len(bots), len(legits)
    tp_b = sum(1 for _, d in bots if d == "BLOCK")
    fp_b = sum(1 for _, d in legits if d == "BLOCK")
    tp_vb = sum(1 for _, d in bots if d in ("VERIFY", "BLOCK"))
    fp_vb = sum(1 for _, d in legits if d in ("VERIFY", "BLOCK"))

    def _prf(tp: int, fp: int, fn: int) -> dict:
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0
        return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}

    return {
        "overall": {
            "n_bot": nb,
            "n_legit": nl,
            "strict_block_only": {
                "tp": tp_b, "fp": fp_b, "fn": nb - tp_b, "tn": nl - fp_b,
                "recall": round(tp_b / nb, 4), "recall_ci": wilson_ci(tp_b, nb),
                "legit_fpr": round(fp_b / nl, 4), "legit_fpr_ci": wilson_ci(fp_b, nl),
                **_prf(tp_b, fp_b, nb - tp_b),
            },
            "mitigation_verify_or_block": {
                "tp": tp_vb, "fp": fp_vb, "fn": nb - tp_vb, "tn": nl - fp_vb,
                "recall": round(tp_vb / nb, 4), "recall_ci": wilson_ci(tp_vb, nb),
                "legit_false_verify_rate": round(fp_vb / nl, 4), "legit_fpr_ci": wilson_ci(fp_vb, nl),
                **_prf(tp_vb, fp_vb, nb - tp_vb),
            },
        },
        "per_scenario": per_scenario,
    }


def main():
    scenarios = build_15_scenarios()
    strategies = [
        "S1_baseline",
        "S2_method_aware",
        "S3_missing_tel_neutral_get",
        "S4_rolling_window_cadence",
        "S5_correlation_aware_shadow",
    ]

    # Explicit invariance check: identical detector-visible inputs (#02 vs #08) MUST yield identical outcomes
    sc_02 = scenarios[1].sessions[0]
    sc_08 = scenarios[7].sessions[0]
    invariance_ok = True
    for st in strategies:
        if evaluate_session(st, sc_02) != evaluate_session(st, sc_08):
            invariance_ok = False

    results = {
        "detector_input_invariance_verified": invariance_ok,
        "strategies": {st: summarize(st, scenarios) for st in strategies},
    }
    out_path = OUT_DIR / "strategy_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("Detector-input invariance (02_legit_rapid_5get == 08_bot_burst_partial_stealth):", invariance_ok)
    for st, data in results["strategies"].items():
        ov = data["overall"]
        sb = ov["strict_block_only"]
        mv = ov["mitigation_verify_or_block"]
        print(
            f"{st:28s} | BLOCK R={sb['recall']:.4f} FPR={sb['legit_fpr']:.4f} | "
            f"V+B P={mv['precision']:.4f} R={mv['recall']:.4f} F1={mv['f1']:.4f} LegitFalseVerify={mv['legit_false_verify_rate']:.4f}"
        )


if __name__ == "__main__":
    main()
