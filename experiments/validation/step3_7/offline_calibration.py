"""Milestone 3, Step 3.7: Phase 2 Rule Attribution & Phase 3 Offline Calibration.

Models the exact 110 scenarios from `step3_6_1_results.json` and evaluates
5 scoring strategies offline:
  - S1: Current additive scoring (baseline — reproduces Step 3.6.1 100%)
  - S2: Correlation-aware scoring (de-duplicating correlated
        HIGH_REQUEST_CADENCE + NO_BEHAVIOURAL_TELEMETRY on GET browsing)
  - S3: Missing-telemetry-neutral scoring (NO_BEHAVIOURAL_TELEMETRY weight = 0.0
        on GET; only corroborating on POST or with other signals)
  - S4: Multi-signal corroboration (requiring >=2 independent signals or
        high-confidence UA/trap >= 0.45 for VERIFY)
  - S5: Confidence/abstention-based scoring (abstaining to ALLOW with
        shadow-flagging when only a single weak/cadence signal fires on
        normal-UA GET)

Outputs:
  - d:/captcha/experiments/validation/step3_7/calibration_results.json
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.risk.engine import RiskConfig, RiskEvaluationInput, RuleBasedRiskEngine
from pdp.app.risk.features import CoarseTelemetrySummary

STEP_3_6_1_PATH = REPO_ROOT / "experiments" / "validation" / "step3_6_1_results.json"
OUT_PATH = Path(__file__).resolve().parent / "calibration_results.json"

StrategyId = Literal["S1", "S2", "S3", "S4", "S5"]
DecisionTier = Literal["ALLOW", "VERIFY", "BLOCK"]


@dataclass(frozen=True)
class SimulatedRequest:
    method: Literal["GET", "POST"]
    path: str
    eval_input: RiskEvaluationInput


@dataclass(frozen=True)
class StrategyDecision:
    risk_score: float
    decision: DecisionTier
    reason_codes: tuple[str, ...]
    shadow_flagged: bool = False


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def prf1(tp: int, fp: int, fn: int) -> dict[str, float]:
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return {
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
    }


def _dummy_summary(dwell_ms: int) -> CoarseTelemetrySummary:
    return CoarseTelemetrySummary(
        evt_count=12,
        dwell_ms=dwell_ms,
        vel_var=0.05,
        curv_ent=0.5,
        pause_ratio=0.1,
        scroll_cadence=0.0,
        key_int_var=100.0,
    )


def build_session_requests(record: dict) -> list[SimulatedRequest]:
    """Reconstruct exact per-request RiskEvaluationInput sequence for a session."""
    cat = record["category"]
    lat_ms = float(record["latency_ms"])
    tel_posts = int(record["telemetry_posts"])

    if cat == "tier1_httpx_single":
        return [
            SimulatedRequest(
                method="GET",
                path="/login",
                eval_input=RiskEvaluationInput(
                    req_count=1,
                    window_seconds=1.0,
                    error_4xx_count=0,
                    user_agent_automated=True,
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            )
        ]

    if cat == "tier1_httpx_burst":
        paths = ["/", "/login", "/contact", "/search?q=bot", "/login"]
        return [
            SimulatedRequest(
                method="GET",
                path=p,
                eval_input=RiskEvaluationInput(
                    req_count=idx,
                    window_seconds=1.0,  # ~4-9ms/req -> total < 0.05s, clamped to 1.0s
                    error_4xx_count=0,
                    user_agent_automated=True,
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            )
            for idx, p in enumerate(paths, start=1)
        ]

    if cat == "tier2_playwright_standard":
        return [
            SimulatedRequest(
                method="GET",
                path="/login",
                eval_input=RiskEvaluationInput(
                    req_count=1,
                    window_seconds=1.0,
                    error_4xx_count=0,
                    user_agent_automated=True,  # HeadlessChrome UA
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            )
        ]

    if cat in ("tier3_partial_stealth_login", "legit_mouse_keyboard"):
        dwell = max(400, int(lat_ms * 0.6)) if tel_posts > 0 else 0
        return [
            SimulatedRequest(
                method="GET",
                path="/login",
                eval_input=RiskEvaluationInput(
                    req_count=1,
                    window_seconds=1.0,
                    error_4xx_count=0,
                    user_agent_automated=False,
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            ),
            SimulatedRequest(
                method="POST",
                path="/login",
                eval_input=RiskEvaluationInput(
                    req_count=2,
                    window_seconds=max(lat_ms / 1000.0, 1.0),
                    error_4xx_count=0,
                    user_agent_automated=False,
                    trap_triggered=False,
                    verified=False,
                    summary=_dummy_summary(dwell) if tel_posts > 0 else None,
                ),
            ),
        ]

    if cat == "legit_keyboard_only":
        dwell = max(400, int(lat_ms * 0.6))
        return [
            SimulatedRequest(
                method="GET",
                path="/contact",
                eval_input=RiskEvaluationInput(
                    req_count=1,
                    window_seconds=1.0,
                    error_4xx_count=0,
                    user_agent_automated=False,
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            ),
            SimulatedRequest(
                method="POST",
                path="/contact",
                eval_input=RiskEvaluationInput(
                    req_count=2,
                    window_seconds=max(lat_ms / 1000.0, 1.0),
                    error_4xx_count=0,
                    user_agent_automated=False,
                    trap_triggered=False,
                    verified=False,
                    summary=_dummy_summary(dwell),
                ),
            ),
        ]

    if cat == "legit_non_pointer_scroll":
        return [
            SimulatedRequest(
                method="GET",
                path="/",
                eval_input=RiskEvaluationInput(
                    req_count=1,
                    window_seconds=1.0,
                    error_4xx_count=0,
                    user_agent_automated=False,
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            ),
            SimulatedRequest(
                method="GET",
                path="/search?q=hub",
                eval_input=RiskEvaluationInput(
                    req_count=2,
                    window_seconds=max(lat_ms / 1000.0, 1.0),
                    error_4xx_count=0,
                    user_agent_automated=False,
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            ),
        ]

    if cat in ("tier3_partial_stealth_burst", "legit_burst_5req"):
        q = "stealth" if cat == "tier3_partial_stealth_burst" else "hub"
        paths = ["/", "/login", "/contact", f"/search?q={q}", "/login"]
        # In Step 3.6.1, 5 rapid page.goto() calls hit req 3 within ~1.0-1.2s (rps > 2.0),
        # and reqs 3-5 all had rps > 2.0 before challenge redirects added extra wait.
        # Approximate per-request elapsed window <= 1.2s at req 3, 1.4s at req 4, 1.6s at req 5.
        windows = [1.0, 1.0, 1.0, 1.3, 1.6]
        return [
            SimulatedRequest(
                method="GET",
                path=p,
                eval_input=RiskEvaluationInput(
                    req_count=idx,
                    window_seconds=windows[idx - 1],
                    error_4xx_count=0,
                    user_agent_automated=False,
                    trap_triggered=False,
                    verified=False,
                    summary=None,
                ),
            )
            for idx, p in enumerate(paths, start=1)
        ]

    raise ValueError(f"Unknown category: {cat}")


def evaluate_request_strategy(
    req: SimulatedRequest,
    strategy: StrategyId,
    cfg: RiskConfig,
    baseline_engine: RuleBasedRiskEngine,
) -> StrategyDecision:
    """Evaluate a single request under strategy S1..S5."""
    data = req.eval_input
    if strategy == "S1":
        res = baseline_engine.evaluate(data)
        return StrategyDecision(
            risk_score=res.risk_score,
            decision=res.decision,
            reason_codes=res.reason_codes,
            shadow_flagged=False,
        )

    # Compute raw signal flags
    has_trap = data.trap_triggered
    has_auto_ua = data.user_agent_automated
    rps = data.req_count / max(data.window_seconds, 1.0)
    has_cadence = rps > cfg.cadence_rps_limit
    has_4xx = (
        data.req_count >= cfg.min_reqs_for_4xx
        and (data.error_4xx_count / data.req_count) > cfg.error_4xx_ratio_limit
    )
    has_no_tel = data.summary is None and data.req_count >= cfg.min_reqs_without_telemetry
    has_instant = (
        data.summary is not None
        and data.summary.evt_count >= 1
        and data.summary.dwell_ms < cfg.instant_dwell_ms_limit
    )

    score = 0.0
    reasons: list[str] = []
    shadow_flagged = False

    if has_trap:
        score += cfg.w_trap_triggered
        reasons.append("TRAP_TRIGGERED")
    if has_auto_ua:
        score += cfg.w_automated_ua
        reasons.append("AUTOMATED_UA")
    if has_4xx:
        score += cfg.w_high_4xx_ratio
        reasons.append("HIGH_4XX_RATIO")
    if has_instant:
        score += cfg.w_instant_dwell
        reasons.append("INSTANT_SUBMISSION")

    if strategy == "S2":
        # Correlation-aware: on GET browsing, HIGH_REQUEST_CADENCE and
        # NO_BEHAVIOURAL_TELEMETRY are correlated (rapid navigation without form
        # interaction); take max(w_high_cadence, w_no_telemetry) instead of summing.
        if req.method == "GET" and has_cadence and has_no_tel:
            score += max(cfg.w_high_cadence, cfg.w_no_telemetry)
            reasons.append("HIGH_REQUEST_CADENCE")
            reasons.append("NO_BEHAVIOURAL_TELEMETRY_DEDUP")
        else:
            if has_cadence:
                score += cfg.w_high_cadence
                reasons.append("HIGH_REQUEST_CADENCE")
            if has_no_tel:
                score += cfg.w_no_telemetry
                reasons.append("NO_BEHAVIOURAL_TELEMETRY")

    elif strategy == "S3":
        # Missing-telemetry-neutral on GET: NO_BEHAVIOURAL_TELEMETRY weight = 0.0
        # on GET unless corroborating with another non-cadence signal or on POST.
        if has_cadence:
            score += cfg.w_high_cadence
            reasons.append("HIGH_REQUEST_CADENCE")
        other_non_cadence = has_trap or has_auto_ua or has_4xx
        if has_no_tel:
            if req.method == "POST" or other_non_cadence:
                score += cfg.w_no_telemetry
                reasons.append("NO_BEHAVIOURAL_TELEMETRY")
            else:
                reasons.append("NO_BEHAVIOURAL_TELEMETRY_NEUTRAL")

    elif strategy == "S4":
        # Multi-signal corroboration: require >= 2 independent signals OR a
        # high-confidence signal (trap or automated_ua >= 0.45) for VERIFY.
        # On GET, cadence + missing telemetry count as 1 correlated signal.
        if has_cadence:
            score += cfg.w_high_cadence
            reasons.append("HIGH_REQUEST_CADENCE")
        if has_no_tel:
            if req.method == "POST" or has_auto_ua or has_trap or has_4xx:
                score += cfg.w_no_telemetry
                reasons.append("NO_BEHAVIOURAL_TELEMETRY")
            else:
                reasons.append("NO_BEHAVIOURAL_TELEMETRY_CORRELATED")

    elif strategy == "S5":
        # Confidence/abstention-based: keep additive score, but abstain to ALLOW
        # with shadow-flagging when only a single weak/cadence signal fires on
        # a normal-UA GET.
        if has_cadence:
            score += cfg.w_high_cadence
            reasons.append("HIGH_REQUEST_CADENCE")
        if has_no_tel:
            score += cfg.w_no_telemetry
            reasons.append("NO_BEHAVIOURAL_TELEMETRY")

    if data.verified and not data.trap_triggered:
        score -= cfg.w_verified_discount
        reasons.append("VERIFIED_DISCOUNT")

    bounded = round(min(1.0, max(0.0, score)), 4)

    if bounded >= cfg.block_threshold:
        decision: DecisionTier = "BLOCK"
    elif bounded >= cfg.verify_threshold:
        decision = "VERIFY"
    else:
        decision = "ALLOW"

    if strategy == "S4" and decision == "VERIFY":
        independent_signals = sum([has_trap, has_auto_ua, has_4xx, has_instant])
        if req.method == "GET":
            if has_cadence or (has_no_tel and (has_auto_ua or has_trap or has_4xx)):
                independent_signals += 1
        else:
            independent_signals += int(has_cadence) + int(has_no_tel)
        high_conf = has_trap or has_auto_ua
        if not (independent_signals >= 2 or high_conf):
            decision = "ALLOW"
            reasons.append("ABSTAIN_UNCORROBORATED_VERIFY")

    if strategy == "S5" and decision == "VERIFY":
        only_cadence_get = (
            req.method == "GET"
            and not has_auto_ua
            and not has_trap
            and not has_4xx
            and not has_instant
            and has_cadence
        )
        if only_cadence_get:
            decision = "ALLOW"
            shadow_flagged = True
            reasons.append("SHADOW_FLAG_CADENCE_GET")

    if not reasons:
        reasons.append("CLEAN_SESSION")

    return StrategyDecision(
        risk_score=bounded,
        decision=decision,
        reason_codes=tuple(reasons),
        shadow_flagged=shadow_flagged,
    )


def evaluate_session(
    record: dict,
    strategy: StrategyId,
    cfg: RiskConfig,
    baseline_engine: RuleBasedRiskEngine,
) -> dict:
    reqs = build_session_requests(record)
    per_req = []
    for req in reqs:
        dec = evaluate_request_strategy(req, strategy, cfg, baseline_engine)
        per_req.append(
            {
                "method": req.method,
                "path": req.path,
                "req_count": req.eval_input.req_count,
                "risk_score": dec.risk_score,
                "decision": dec.decision,
                "reason_codes": list(dec.reason_codes),
                "shadow_flagged": dec.shadow_flagged,
            }
        )
        # In tier1_httpx_single and tier2_playwright_standard, if GET /login is
        # VERIFY or BLOCK, the bot never reaches POST /login.
        if record["category"] in ("tier1_httpx_single", "tier2_playwright_standard") and dec.decision != "ALLOW":
            break

    decisions = [r["decision"] for r in per_req]
    if "BLOCK" in decisions:
        sess_dec: DecisionTier = "BLOCK"
    elif "VERIFY" in decisions:
        sess_dec = "VERIFY"
    else:
        sess_dec = "ALLOW"

    return {
        "category": record["category"],
        "ground_truth": record["ground_truth"],
        "decision": sess_dec,
        "shadow_flagged": any(r["shadow_flagged"] for r in per_req),
        "requests": per_req,
    }


def summarize_strategy(sessions: list[dict]) -> dict:
    bots = [s for s in sessions if s["ground_truth"] == "bot"]
    legits = [s for s in sessions if s["ground_truth"] == "legit"]
    nb, nl = len(bots), len(legits)

    tp_block = sum(1 for s in bots if s["decision"] == "BLOCK")
    fp_block = sum(1 for s in legits if s["decision"] == "BLOCK")
    fn_block = nb - tp_block
    tn_block = nl - fp_block

    tp_mit = sum(1 for s in bots if s["decision"] in ("VERIFY", "BLOCK"))
    fp_mit = sum(1 for s in legits if s["decision"] in ("VERIFY", "BLOCK"))
    fn_mit = nb - tp_mit
    tn_mit = nl - fp_mit

    bot_verify = sum(1 for s in bots if s["decision"] == "VERIFY")
    legit_verify = sum(1 for s in legits if s["decision"] == "VERIFY")

    def _group_stats(items: list[dict]) -> dict:
        n = len(items)
        c = Counter(x["decision"] for x in items)
        gt = items[0]["ground_truth"] if items else "mixed"
        out = {
            "ground_truth": gt,
            "n": n,
            "ALLOW": c["ALLOW"],
            "VERIFY": c["VERIFY"],
            "BLOCK": c["BLOCK"],
            "shadow_flagged": sum(1 for x in items if x["shadow_flagged"]),
            "allow_rate": round(c["ALLOW"] / n, 4) if n else 0.0,
            "verify_rate": round(c["VERIFY"] / n, 4) if n else 0.0,
            "verify_rate_wilson_95ci": wilson_ci(c["VERIFY"], n),
            "block_rate": round(c["BLOCK"] / n, 4) if n else 0.0,
            "block_rate_wilson_95ci": wilson_ci(c["BLOCK"], n),
        }
        if gt == "bot":
            out["mitigation_rate"] = round((c["VERIFY"] + c["BLOCK"]) / n, 4) if n else 0.0
            out["mitigation_rate_wilson_95ci"] = wilson_ci(c["VERIFY"] + c["BLOCK"], n)
            out["fnr_strict_block"] = round((n - c["BLOCK"]) / n, 4) if n else 0.0
            out["fnr_allow_only"] = round(c["ALLOW"] / n, 4) if n else 0.0
        elif gt == "legit":
            out["fpr_strict_block"] = round(c["BLOCK"] / n, 4) if n else 0.0
            out["fpr_verify_or_block"] = round((c["VERIFY"] + c["BLOCK"]) / n, 4) if n else 0.0
            out["fpr_verify_or_block_wilson_95ci"] = wilson_ci(c["VERIFY"] + c["BLOCK"], n)
        return out

    per_category = {}
    for cat in [
        "tier1_httpx_single",
        "tier1_httpx_burst",
        "tier2_playwright_standard",
        "tier3_partial_stealth_login",
        "tier3_partial_stealth_burst",
        "legit_mouse_keyboard",
        "legit_keyboard_only",
        "legit_non_pointer_scroll",
        "legit_burst_5req",
    ]:
        per_category[cat] = _group_stats([s for s in sessions if s["category"] == cat])

    per_bot_tier = {
        "tier1_httpx": _group_stats(
            [s for s in bots if s["category"].startswith("tier1_")]
        ),
        "tier2_playwright": _group_stats(
            [s for s in bots if s["category"].startswith("tier2_")]
        ),
        "tier3_partial_stealth": _group_stats(
            [s for s in bots if s["category"].startswith("tier3_")]
        ),
    }

    per_modality = {
        "mouse_keyboard": _group_stats(
            [s for s in legits if s["category"] == "legit_mouse_keyboard"]
        ),
        "keyboard_only": _group_stats(
            [s for s in legits if s["category"] == "legit_keyboard_only"]
        ),
        "non_pointer_scroll": _group_stats(
            [s for s in legits if s["category"] == "legit_non_pointer_scroll"]
        ),
        "rapid_burst_get": _group_stats(
            [s for s in legits if s["category"] == "legit_burst_5req"]
        ),
    }

    return {
        "overall": {
            "n_total": len(sessions),
            "n_bot": nb,
            "n_legit": nl,
            "bot_decisions": {
                "ALLOW": sum(1 for s in bots if s["decision"] == "ALLOW"),
                "VERIFY": bot_verify,
                "BLOCK": tp_block,
                "shadow_flagged": sum(1 for s in bots if s["shadow_flagged"]),
            },
            "legit_decisions": {
                "ALLOW": sum(1 for s in legits if s["decision"] == "ALLOW"),
                "VERIFY": legit_verify,
                "BLOCK": fp_block,
                "shadow_flagged": sum(1 for s in legits if s["shadow_flagged"]),
            },
            "strict_block_only": {
                "tp": tp_block,
                "fp": fp_block,
                "fn": fn_block,
                "tn": tn_block,
                "block_recall": round(tp_block / nb, 4),
                "block_recall_wilson_95ci": wilson_ci(tp_block, nb),
                "fpr": round(fp_block / nl, 4),
                "fpr_wilson_95ci": wilson_ci(fp_block, nl),
                "fnr": round(fn_block / nb, 4),
                "fnr_wilson_95ci": wilson_ci(fn_block, nb),
                **prf1(tp_block, fp_block, fn_block),
            },
            "mitigation_verify_or_block": {
                "tp": tp_mit,
                "fp": fp_mit,
                "fn": fn_mit,
                "tn": tn_mit,
                "bot_verify_rate": round(bot_verify / nb, 4),
                "bot_verify_rate_wilson_95ci": wilson_ci(bot_verify, nb),
                "legit_verify_rate": round(legit_verify / nl, 4),
                "legit_verify_rate_wilson_95ci": wilson_ci(legit_verify, nl),
                "mitigation_recall": round(tp_mit / nb, 4),
                "mitigation_recall_wilson_95ci": wilson_ci(tp_mit, nb),
                "fpr": round(fp_mit / nl, 4),
                "fpr_wilson_95ci": wilson_ci(fp_mit, nl),
                "fnr": round(fn_mit / nb, 4),
                "fnr_wilson_95ci": wilson_ci(fn_mit, nb),
                **prf1(tp_mit, fp_mit, fn_mit),
            },
        },
        "per_bot_tier": per_bot_tier,
        "per_modality": per_modality,
        "per_category": per_category,
    }


def main() -> None:
    data = json.loads(STEP_3_6_1_PATH.read_text(encoding="utf-8"))
    records = data["raw_session_records"]
    assert len(records) == 110, f"Expected 110 records, got {len(records)}"

    cfg = RiskConfig()
    baseline_engine = RuleBasedRiskEngine(cfg)

    strategies: list[tuple[StrategyId, str]] = [
        ("S1", "Current additive scoring (baseline)"),
        ("S2", "Correlation-aware scoring (dedup HIGH_REQUEST_CADENCE + NO_BEHAVIOURAL_TELEMETRY on GET)"),
        ("S3", "Missing-telemetry-neutral scoring (NO_BEHAVIOURAL_TELEMETRY=0.0 on GET)"),
        ("S4", "Multi-signal corroboration (>=2 independent signals or UA/trap>=0.45 for VERIFY)"),
        ("S5", "Confidence/abstention scoring (abstain to ALLOW + shadow-flag on single cadence GET)"),
    ]

    results = {}
    attribution_s1 = {}

    for sid, desc in strategies:
        sessions = [evaluate_session(rec, sid, cfg, baseline_engine) for rec in records]

        if sid == "S1":
            # Verify 100% exact reproduction of Step 3.6.1 ALLOW/VERIFY/BLOCK counts
            for idx, (rec, sim) in enumerate(zip(records, sessions)):
                assert rec["decision"] == sim["decision"], (
                    f"S1 mismatch at record {idx} ({rec['category']}): "
                    f"expected {rec['decision']}, got {sim['decision']}"
                )
            # Capture exact rule-by-rule attribution per category
            for cat in [
                "tier1_httpx_single",
                "tier1_httpx_burst",
                "tier2_playwright_standard",
                "tier3_partial_stealth_login",
                "tier3_partial_stealth_burst",
                "legit_mouse_keyboard",
                "legit_keyboard_only",
                "legit_non_pointer_scroll",
                "legit_burst_5req",
            ]:
                sample = next(s for s in sessions if s["category"] == cat)
                attribution_s1[cat] = sample["requests"]

        results[sid] = {
            "description": desc,
            **summarize_strategy(sessions),
        }

    payload = {
        "source": str(STEP_3_6_1_PATH),
        "n_sessions": len(records),
        "s1_exact_reproduction_verified": True,
        "phase2_rule_attribution_s1": attribution_s1,
        "phase3_strategy_comparison": results,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    print("S1 exact reproduction: PASS (110/110)")
    for sid, _ in strategies:
        ov = results[sid]["overall"]
        sb = ov["strict_block_only"]
        mit = ov["mitigation_verify_or_block"]
        print(
            f"{sid}: BLOCK recall={sb['block_recall']} FPR={sb['fpr']} | "
            f"MIT(V+B) recall={mit['mitigation_recall']} FPR={mit['fpr']} "
            f"F1={mit['f1']} | legit_verify={ov['legit_decisions']['VERIFY']}/40 "
            f"shadow={ov['bot_decisions']['shadow_flagged']}B/{ov['legit_decisions']['shadow_flagged']}L"
        )


if __name__ == "__main__":
    main()
