"""Deterministic, explainable rule-based risk engine (baseline, not trained ML).

Note: This module is a heuristic rule-based baseline. Its detection accuracy
and false-positive rates have not yet been empirically established and will be
evaluated in Milestone 4+ using BeCAPTCHA-Mouse and controlled bot/volunteer studies.
"""

from dataclasses import dataclass
from typing import Literal

from pdp.app.risk.features import CoarseTelemetrySummary

DecisionTier = Literal["ALLOW", "VERIFY", "BLOCK"]


@dataclass(frozen=True)
class RiskConfig:
    """Configurable weights and decision thresholds for the rule-based baseline."""

    verify_threshold: float = 0.45
    block_threshold: float = 0.80

    w_trap_triggered: float = 0.85
    w_automated_ua: float = 0.50
    w_high_cadence: float = 0.35
    w_high_4xx_ratio: float = 0.25
    w_no_telemetry: float = 0.20
    w_synthetic_pointer: float = 0.35
    w_instant_dwell: float = 0.30
    w_verified_discount: float = 0.35

    w_get_burst_cadence: float = 0.45
    get_rolling_window_seconds: float = 10.0
    get_rolling_min_samples: int = 6
    get_rolling_rps_limit: float = 2.0
    get_rolling_max_timestamps: int = 64

    cadence_rps_limit: float = 2.0
    min_reqs_for_4xx: int = 5
    error_4xx_ratio_limit: float = 0.50
    min_reqs_without_telemetry: int = 3
    min_events_for_kinematics: int = 10
    synthetic_vel_var_max: float = 1e-4
    synthetic_curv_ent_max: float = 0.25
    instant_dwell_ms_limit: int = 300


@dataclass(frozen=True)
class RiskEvaluationInput:
    """Immutable, framework-independent input to the risk engine."""

    req_count: int
    window_seconds: float
    error_4xx_count: int = 0
    user_agent_automated: bool = False
    trap_triggered: bool = False
    verified: bool = False
    summary: CoarseTelemetrySummary | None = None
    request_method: str = "POST"
    get_rolling_count: int = 0
    get_rolling_window_seconds: float = 1.0


@dataclass(frozen=True)
class RiskDecision:
    """Bounded risk score, discrete decision, and machine-readable reason codes."""

    risk_score: float
    decision: DecisionTier
    reason_codes: tuple[str, ...]


class RuleBasedRiskEngine:
    """Deterministic, pure-function heuristic risk scorer."""

    def __init__(self, config: RiskConfig | None = None) -> None:
        self.config = config or RiskConfig()

    def evaluate(self, data: RiskEvaluationInput) -> RiskDecision:
        cfg = self.config
        score = 0.0
        reasons: list[str] = []

        is_get = data.request_method == "GET"

        if data.trap_triggered:
            score += cfg.w_trap_triggered
            reasons.append("TRAP_TRIGGERED")

        if data.user_agent_automated:
            score += cfg.w_automated_ua
            reasons.append("AUTOMATED_UA")

        if is_get:
            if data.get_rolling_count >= cfg.get_rolling_min_samples:
                roll_rps = data.get_rolling_count / max(data.get_rolling_window_seconds, 1.0)
                if roll_rps > cfg.get_rolling_rps_limit:
                    score += cfg.w_get_burst_cadence
                    reasons.append("ROLLING_GET_BURST_CADENCE")
        else:
            rps = data.req_count / max(data.window_seconds, 1.0)
            if rps > cfg.cadence_rps_limit:
                score += cfg.w_high_cadence
                reasons.append("HIGH_REQUEST_CADENCE")

        if data.req_count >= cfg.min_reqs_for_4xx:
            err_ratio = data.error_4xx_count / data.req_count
            if err_ratio > cfg.error_4xx_ratio_limit:
                score += cfg.w_high_4xx_ratio
                reasons.append("HIGH_4XX_RATIO")

        if data.summary is None:
            if not is_get and data.req_count >= cfg.min_reqs_without_telemetry:
                score += cfg.w_no_telemetry
                reasons.append("NO_BEHAVIOURAL_TELEMETRY")
        else:
            s = data.summary
            # NOTE: SYNTHETIC_ZERO_VARIANCE_POINTER is temporarily disabled in active
            # scoring because evt_count combines pointer, scroll, and keyboard events.
            # Pointer-specific event counts (e.g., pointer_evt_count) are required
            # before this rule can safely be reintroduced without penalizing keyboard-only
            # or scroll-only users. vel_var and curv_ent remain preserved in
            # CoarseTelemetrySummary for Milestone 4+ offline/ML evaluation.
            if s.evt_count >= 1 and s.dwell_ms < cfg.instant_dwell_ms_limit:
                score += cfg.w_instant_dwell
                reasons.append("INSTANT_SUBMISSION")

        if data.verified and not data.trap_triggered:
            score -= cfg.w_verified_discount
            reasons.append("VERIFIED_DISCOUNT")

        bounded_score = round(min(1.0, max(0.0, score)), 4)

        if bounded_score >= cfg.block_threshold:
            decision: DecisionTier = "BLOCK"
        elif bounded_score >= cfg.verify_threshold:
            decision = "VERIFY"
        else:
            decision = "ALLOW"

        if not reasons:
            reasons.append("CLEAN_SESSION")

        return RiskDecision(
            risk_score=bounded_score,
            decision=decision,
            reason_codes=tuple(reasons),
        )
