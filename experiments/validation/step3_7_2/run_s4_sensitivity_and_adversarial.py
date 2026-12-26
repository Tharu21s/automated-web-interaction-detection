"""Step 3.7.2 Phases 2-4: S4 Rolling-Window Threshold Sensitivity & Adversarial Timing.

Strictly offline under experiments/validation/step3_7_2/; reuses scenario
definitions from step3_7_1 without modifying any prior files.
"""

import json
import sys
from collections import Counter
from pathlib import Path

STEP371_DIR = Path(__file__).resolve().parents[1] / "step3_7_1"
sys.path.insert(0, str(STEP371_DIR))

from run_strategy_comparison import (  # noqa: E402
    ScenarioSpec,
    SimSession,
    build_15_scenarios,
    wilson_ci,
)

OUT_DIR = Path(__file__).resolve().parent


def eval_s4_config_request(
    sess: SimSession,
    req_idx: int,
    min_get_samples: int,
    window_s: float,
    get_rps_limit: float = 2.0,
) -> tuple[str, float, list[str]]:
    req_count = req_idx + 1
    t_now = sess.req_timestamps[req_idx]
    has_summary = (
        sess.telemetry_status == "received"
        and sess.dwell_ms is not None
        and sess.evt_count is not None
        and req_idx == len(sess.req_timestamps) - 1
    )

    in_roll = [t for t in sess.req_timestamps[: req_idx + 1] if (t_now - t) <= window_s]
    roll_count = len(in_roll)
    roll_span = max(t_now - in_roll[0], 1.0) if in_roll else 1.0
    roll_rps = roll_count / roll_span

    score = 0.0
    reasons: list[str] = []

    if sess.trap_triggered:
        score += 0.85
        reasons.append("TRAP_TRIGGERED")
    if sess.user_agent_automated:
        score += 0.50
        reasons.append("AUTOMATED_UA")

    if sess.method == "GET":
        if roll_count >= min_get_samples and roll_rps > get_rps_limit:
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

    if sess.verified and not sess.trap_triggered:
        score -= 0.35
        reasons.append("VERIFIED_DISCOUNT")

    score = round(min(1.0, max(0.0, score)), 4)
    if score >= 0.80:
        return "BLOCK", score, reasons
    if score >= 0.45:
        return "VERIFY", score, reasons
    return "ALLOW", score, reasons


def eval_s4_session(
    sess: SimSession,
    min_get_samples: int,
    window_s: float,
) -> tuple[str, float, list[str]]:
    decs = []
    max_sc = 0.0
    all_rs: list[str] = []
    for idx in range(len(sess.req_timestamps)):
        d, sc, rs = eval_s4_config_request(sess, idx, min_get_samples, window_s)
        decs.append(d)
        max_sc = max(max_sc, sc)
        for r in rs:
            if r not in all_rs:
                all_rs.append(r)
    if "BLOCK" in decs:
        return "BLOCK", max_sc, all_rs
    if "VERIFY" in decs:
        return "VERIFY", max_sc, all_rs
    return "ALLOW", max_sc, all_rs


def run_sensitivity(scenarios: list[ScenarioSpec]) -> list[dict]:
    configs = [
        (4, 10.0),
        (6, 10.0),
        (8, 10.0),
        (10, 10.0),
        (4, 5.0),
        (6, 5.0),
        (6, 15.0),
        (8, 15.0),
    ]
    out = []
    for min_s, win_s in configs:
        rows = []
        per_sc = {}
        for sc in scenarios:
            c = Counter()
            for s in sc.sessions:
                dec, _, _ = eval_s4_session(s, min_s, win_s)
                c[dec] += 1
                rows.append((sc.ground_truth, dec))
            per_sc[sc.name] = {"ALLOW": c["ALLOW"], "VERIFY": c["VERIFY"], "BLOCK": c["BLOCK"]}

        bots = [r for r in rows if r[0] == "bot"]
        legits = [r for r in rows if r[0] == "legit"]
        nb, nl = len(bots), len(legits)
        tp_b = sum(1 for _, d in bots if d == "BLOCK")
        fp_b = sum(1 for _, d in legits if d == "BLOCK")
        tp_vb = sum(1 for _, d in bots if d in ("VERIFY", "BLOCK"))
        fp_vb = sum(1 for _, d in legits if d in ("VERIFY", "BLOCK"))
        p = tp_vb / (tp_vb + fp_vb) if (tp_vb + fp_vb) > 0 else 0.0
        r = tp_vb / nb
        f1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0

        out.append({
            "config": f"{min_s}req/{int(win_s)}s",
            "min_get_samples": min_s,
            "window_s": win_s,
            "strict_block_recall": round(tp_b / nb, 4),
            "strict_block_recall_ci": wilson_ci(tp_b, nb),
            "false_block_rate": round(fp_b / nl, 4),
            "false_verify_rate": round(fp_vb / nl, 4),
            "false_verify_rate_ci": wilson_ci(fp_vb, nl),
            "mitigation_recall": round(r, 4),
            "mitigation_recall_ci": wilson_ci(tp_vb, nb),
            "mitigation_precision": round(p, 4),
            "mitigation_f1": round(f1, 4),
            "per_scenario": per_sc,
        })
    return out


def run_adversarial_timing(min_get_samples: int = 6, window_s: float = 10.0) -> list[dict]:
    adv_cases = [
        (
            "A1_just_below_threshold_5req_2s",
            SimSession("adv_1", "GET", (0.0, 0.5, 1.0, 1.5, 2.0), False, "pending", None, None),
        ),
        (
            "A2_just_above_threshold_6req_2_5s",
            SimSession("adv_2", "GET", (0.0, 0.5, 1.0, 1.5, 2.0, 2.5), False, "pending", None, None),
        ),
        (
            "A3_two_bursts_separated_by_11s_pause",
            SimSession(
                "adv_3", "GET",
                (0.0, 0.35, 0.7, 1.05, 1.4, 12.5, 12.85, 13.2, 13.55, 13.9),
                False, "pending", None, None,
            ),
        ),
        (
            "A4_slow_distributed_12req_1_8s_spacing",
            SimSession(
                "adv_4", "GET",
                tuple(round(i * 1.8, 2) for i in range(12)),
                False, "pending", None, None,
            ),
        ),
        (
            "A5_repeated_mini_bursts_4_pause_2s_4",
            SimSession(
                "adv_5", "GET",
                (0.0, 0.3, 0.6, 0.9, 2.9, 3.2, 3.5, 3.8),
                False, "pending", None, None,
            ),
        ),
    ]
    res = []
    for name, sess in adv_cases:
        dec, max_sc, reasons = eval_s4_session(sess, min_get_samples, window_s)
        res.append({
            "case": name,
            "n_requests": len(sess.req_timestamps),
            "duration_s": sess.req_timestamps[-1] - sess.req_timestamps[0],
            "decision": dec,
            "max_score": max_sc,
            "reasons": reasons,
        })
    return res


def main():
    scenarios = build_15_scenarios()
    sensitivity = run_sensitivity(scenarios)
    adversarial = run_adversarial_timing(min_get_samples=6, window_s=10.0)

    out = {
        "sensitivity_sweep": sensitivity,
        "adversarial_timing_6req_10s": adversarial,
    }
    (OUT_DIR / "s4_robustness_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    print("=== S4 SENSITIVITY SWEEP (15 Scenarios, N=150) ===")
    for row in sensitivity:
        print(
            f"{row['config']:10s} | FalseVerify={row['false_verify_rate']:.4f} | "
            f"MitRecall={row['mitigation_recall']:.4f} P={row['mitigation_precision']:.4f} F1={row['mitigation_f1']:.4f} | "
            f"BlockR={row['strict_block_recall']:.4f}"
        )
    print("\n=== ADVERSARIAL TIMING (6req/10s) ===")
    for row in adversarial:
        print(f"{row['case']:38s} -> {row['decision']:6s} (score={row['max_score']}, reasons={row['reasons']})")


if __name__ == "__main__":
    main()
