"""Application container wiring settings, store, risk engine, and bounded worker slots."""

import threading
from dataclasses import dataclass, field

from pdp.app.config import PDPSettings
from pdp.app.metrics import AggregateMetrics
from pdp.app.risk.engine import RuleBasedRiskEngine
from pdp.app.security.rate_limit import GlobalSlidingWindowLimiter
from pdp.app.store.base import SessionStore
from pdp.app.store.memory_ttl import InMemoryTTLSessionStore


@dataclass
class PDPContainer:
    settings: PDPSettings
    store: SessionStore
    risk_engine: RuleBasedRiskEngine
    metrics: AggregateMetrics
    challenge_new_session_limiter: GlobalSlidingWindowLimiter
    challenge_dispatch_limiter: GlobalSlidingWindowLimiter
    _worker_lock: threading.Lock = field(default_factory=threading.Lock)
    _active_workers: int = 0

    @classmethod
    def build(
        cls,
        settings: PDPSettings | None = None,
        store: SessionStore | None = None,
        risk_engine: RuleBasedRiskEngine | None = None,
    ) -> "PDPContainer":
        cfg = settings or PDPSettings()
        return cls(
            settings=cfg,
            store=store or InMemoryTTLSessionStore(
                maxsize=cfg.session_max_size,
                ttl_seconds=cfg.session_ttl_seconds,
            ),
            risk_engine=risk_engine or RuleBasedRiskEngine(),
            metrics=AggregateMetrics(db_path=cfg.metrics_db_path),
            challenge_new_session_limiter=GlobalSlidingWindowLimiter(
                limit=cfg.challenge_global_new_session_limit,
                window_seconds=float(cfg.challenge_rate_window_seconds),
            ),
            challenge_dispatch_limiter=GlobalSlidingWindowLimiter(
                limit=cfg.challenge_global_dispatch_limit,
                window_seconds=float(cfg.challenge_rate_window_seconds),
            ),
        )

    def try_reserve_worker(self) -> bool:
        """Atomically reserve a bounded worker-thread slot; returns False if saturated."""
        with self._worker_lock:
            if self._active_workers >= self.settings.max_concurrent_evaluations:
                return False
            self._active_workers += 1
            return True

    def release_worker(self) -> None:
        """Release a worker-thread slot when the synchronous thread actually finishes."""
        with self._worker_lock:
            if self._active_workers > 0:
                self._active_workers -= 1

    @property
    def active_workers(self) -> int:
        with self._worker_lock:
            return self._active_workers
