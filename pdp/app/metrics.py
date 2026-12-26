"""Thread-safe aggregate-only operational counters and bounded privacy-safe event log."""

import json
import logging
import os
import sqlite3
import threading
from collections import deque
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

_REASON_TO_COUNTER: dict[str, str] = {
    "AUTOMATED_UA": "rule_automated_ua",
    "ROLLING_GET_BURST_CADENCE": "rule_rolling_get_burst",
    "HIGH_REQUEST_CADENCE": "rule_high_post_cadence",
    "NO_BEHAVIOURAL_TELEMETRY": "rule_no_telemetry",
    "INSTANT_SUBMISSION": "rule_instant_submission",
}

EVENT_BUFFER_MAXLEN = 50


@dataclass
class MetricsSnapshot:
    requests_total: int = 0
    allow_count: int = 0
    verify_count: int = 0
    block_count: int = 0
    evaluate_timeouts: int = 0
    telemetry_accepted: int = 0
    telemetry_rejected: int = 0
    trap_shadow_hits: int = 0
    challenge_served: int = 0
    challenge_verified: int = 0
    challenge_failed: int = 0
    challenge_expired: int = 0
    challenge_replay_rejected: int = 0
    challenge_rate_limited: int = 0
    rule_automated_ua: int = 0
    rule_rolling_get_burst: int = 0
    rule_high_post_cadence: int = 0
    rule_no_telemetry: int = 0
    rule_instant_submission: int = 0
    sessions_created: int = 0
    active_sessions: int = 0


_PERSISTED_COUNTER_FIELDS: frozenset[str] = frozenset(
    f.name for f in fields(MetricsSnapshot) if f.name != "active_sessions"
)


class AggregateMetrics:
    """Thread-safe counter and bounded event store exposing zero PII or session IDs."""

    def __init__(self, db_path: str | None = None) -> None:
        self._lock = threading.Lock()
        self._counts = MetricsSnapshot()
        self._events: deque[dict[str, Any]] = deque(maxlen=EVENT_BUFFER_MAXLEN)
        self._conn: sqlite3.Connection | None = None
        self._persistence_status: str = "disabled"
        self._next_event_id: int = 1

        clean_path = db_path.strip() if isinstance(db_path, str) else ""
        if clean_path:
            self._init_sqlite(clean_path)

    def _degrade_persistence_locked(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass
            self._conn = None
        self._persistence_status = "degraded"
        logger.warning("Metrics persistence degraded; continuing with in-memory storage")

    def _init_sqlite(self, db_path: str) -> None:
        with self._lock:
            try:
                parent = os.path.dirname(db_path)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                conn = sqlite3.connect(db_path, timeout=0.5, check_same_thread=False)
                conn.isolation_level = None
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
                conn.execute("PRAGMA busy_timeout=500;")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS metrics_counters (
                        name TEXT PRIMARY KEY,
                        value INTEGER NOT NULL
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS security_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts_utc TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        decision TEXT NOT NULL,
                        reason_codes_json TEXT NOT NULL,
                        method TEXT NOT NULL,
                        risk_score REAL,
                        pdp_status INTEGER
                    );
                    """
                )
                # Non-destructive schema migration for existing volumes
                for col_sql in (
                    "ALTER TABLE security_events ADD COLUMN risk_score REAL;",
                    "ALTER TABLE security_events ADD COLUMN pdp_status INTEGER;",
                ):
                    try:
                        conn.execute(col_sql)
                    except sqlite3.OperationalError:
                        pass

                for name, val in conn.execute("SELECT name, value FROM metrics_counters"):
                    if (
                        name in _PERSISTED_COUNTER_FIELDS
                        and isinstance(val, int)
                        and not isinstance(val, bool)
                        and val >= 0
                    ):
                        setattr(self._counts, name, val)

                seq_row = conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) FROM sqlite_sequence WHERE name='security_events';"
                ).fetchone()
                max_seq = int(seq_row[0]) if seq_row and seq_row[0] is not None else 0

                rows = conn.execute(
                    """
                    SELECT id, ts_utc, event_type, decision, reason_codes_json, method, risk_score, pdp_status
                    FROM (
                        SELECT id, ts_utc, event_type, decision, reason_codes_json, method, risk_score, pdp_status
                        FROM security_events
                        ORDER BY id DESC
                        LIMIT ?
                    )
                    ORDER BY id ASC;
                    """,
                    (EVENT_BUFFER_MAXLEN,),
                ).fetchall()
                max_row_id = 0
                for eid, ts_utc, event_type, decision, reason_codes_json, method, risk_score, pdp_status in rows:
                    codes = json.loads(reason_codes_json)
                    if not isinstance(codes, list) or not all(isinstance(c, str) for c in codes):
                        raise ValueError("Invalid persisted reason_codes")
                    int_eid = int(eid)
                    if int_eid > max_row_id:
                        max_row_id = int_eid
                    self._events.append(
                        {
                            "event_id": int_eid,
                            "ts_utc": str(ts_utc),
                            "event_type": str(event_type),
                            "decision": str(decision),
                            "reason_codes": codes,
                            "method": str(method),
                            "risk_score": float(risk_score) if risk_score is not None else None,
                            "pdp_status": int(pdp_status) if pdp_status is not None else None,
                        }
                    )

                self._next_event_id = max(max_seq, max_row_id) + 1
                self._conn = conn
                self._persistence_status = "healthy"
            except (sqlite3.Error, OSError, ValueError, json.JSONDecodeError):
                self._counts = MetricsSnapshot()
                self._events.clear()
                self._degrade_persistence_locked()

    def _persist_locked(
        self,
        counter_names: Sequence[str],
        event: dict[str, Any] | None = None,
    ) -> None:
        if self._conn is None:
            return
        try:
            self._conn.execute("BEGIN IMMEDIATE;")
            for name in counter_names:
                if name in _PERSISTED_COUNTER_FIELDS:
                    val = int(getattr(self._counts, name))
                    self._conn.execute(
                        """
                        INSERT INTO metrics_counters(name, value)
                        VALUES (?, ?)
                        ON CONFLICT(name) DO UPDATE SET value = excluded.value;
                        """,
                        (name, val),
                    )
            if event is not None:
                self._conn.execute(
                    """
                    INSERT INTO security_events(
                        id, ts_utc, event_type, decision, reason_codes_json, method, risk_score, pdp_status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        event["event_id"],
                        event["ts_utc"],
                        event["event_type"],
                        event["decision"],
                        json.dumps(event["reason_codes"]),
                        event["method"],
                        event["risk_score"],
                        event["pdp_status"],
                    ),
                )
                self._conn.execute(
                    """
                    DELETE FROM security_events
                    WHERE id NOT IN (
                        SELECT id FROM security_events ORDER BY id DESC LIMIT ?
                    );
                    """,
                    (EVENT_BUFFER_MAXLEN,),
                )
            self._conn.execute("COMMIT;")
        except (sqlite3.Error, OSError):
            try:
                self._conn.execute("ROLLBACK;")
            except sqlite3.Error:
                pass
            self._degrade_persistence_locked()

    def _inc_locked(self, field: str, amount: int = 1) -> None:
        current = getattr(self._counts, field)
        setattr(self._counts, field, current + amount)

    def _append_event_locked(
        self,
        *,
        event_type: str,
        decision: str,
        reason_codes: Sequence[str],
        method: str,
        risk_score: float | None = None,
        pdp_status: int | None = None,
    ) -> dict[str, Any]:
        eid = self._next_event_id
        self._next_event_id += 1
        ev = {
            "event_id": eid,
            "ts_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event_type": event_type,
            "decision": decision,
            "reason_codes": list(reason_codes),
            "method": method,
            "risk_score": risk_score,
            "pdp_status": pdp_status,
        }
        self._events.append(ev)
        return ev

    def inc(self, field: str, amount: int = 1) -> None:
        with self._lock:
            self._inc_locked(field, amount)
            self._persist_locked((field,))

    def record_event(
        self,
        *,
        event_type: str,
        decision: str,
        reason_codes: Sequence[str],
        method: str,
        counter_field: str | None = None,
        risk_score: float | None = None,
        pdp_status: int | None = None,
    ) -> None:
        """Atomically increment an optional counter and record a privacy-safe event."""
        with self._lock:
            updated_counters: list[str] = []
            if counter_field is not None:
                self._inc_locked(counter_field, 1)
                updated_counters.append(counter_field)
            ev = self._append_event_locked(
                event_type=event_type,
                decision=decision,
                reason_codes=reason_codes,
                method=method,
                risk_score=risk_score,
                pdp_status=pdp_status,
            )
            self._persist_locked(updated_counters, ev)

    def record_evaluation(
        self,
        *,
        decision: str,
        reason_codes: Sequence[str],
        method: str,
        is_timeout: bool = False,
        risk_score: float | None = None,
        pdp_status: int | None = None,
    ) -> None:
        """Atomically record evaluation decision, contributing rule counters, and event."""
        with self._lock:
            if is_timeout:
                self._inc_locked("evaluate_timeouts", 1)
                ev = self._append_event_locked(
                    event_type="evaluate_timeout",
                    decision="ALLOW",
                    reason_codes=["EVALUATE_TIMEOUT_FAIL_OPEN"],
                    method=method,
                    risk_score=0.0 if risk_score is None else risk_score,
                    pdp_status=200 if pdp_status is None else pdp_status,
                )
                self._persist_locked(("evaluate_timeouts",), ev)
                return

            updated_counters: list[str] = []
            if decision == "BLOCK":
                self._inc_locked("block_count", 1)
                updated_counters.append("block_count")
            elif decision == "VERIFY":
                self._inc_locked("verify_count", 1)
                updated_counters.append("verify_count")
            else:
                self._inc_locked("allow_count", 1)
                updated_counters.append("allow_count")

            for code in reason_codes:
                counter = _REASON_TO_COUNTER.get(code)
                if counter is not None:
                    self._inc_locked(counter, 1)
                    updated_counters.append(counter)

            ev_to_save: dict[str, Any] | None = None
            if decision in ("VERIFY", "BLOCK"):
                ev_to_save = self._append_event_locked(
                    event_type="evaluate_decision",
                    decision=decision,
                    reason_codes=reason_codes,
                    method=method,
                    risk_score=risk_score,
                    pdp_status=pdp_status,
                )

            self._persist_locked(updated_counters, ev_to_save)

    def clear_events(self) -> bool:
        """Clear persisted and in-memory events while preserving counters and event_id sequence."""
        with self._lock:
            if self._persistence_status == "degraded":
                return False
            if self._conn is not None:
                try:
                    self._conn.execute("BEGIN IMMEDIATE;")
                    self._conn.execute("DELETE FROM security_events;")
                    self._conn.execute("COMMIT;")
                except (sqlite3.Error, OSError):
                    try:
                        self._conn.execute("ROLLBACK;")
                    except sqlite3.Error:
                        pass
                    self._degrade_persistence_locked()
                    return False
            self._events.clear()
            return True

    def reset_all(self) -> bool:
        """Atomically reset all cumulative counters and events while preserving event_id sequence."""
        with self._lock:
            if self._persistence_status == "degraded":
                return False
            if self._conn is not None:
                try:
                    self._conn.execute("BEGIN IMMEDIATE;")
                    self._conn.execute("DELETE FROM metrics_counters;")
                    self._conn.execute("DELETE FROM security_events;")
                    self._conn.execute("COMMIT;")
                except (sqlite3.Error, OSError):
                    try:
                        self._conn.execute("ROLLBACK;")
                    except sqlite3.Error:
                        pass
                    self._degrade_persistence_locked()
                    return False
            self._counts = MetricsSnapshot()
            self._events.clear()
            return True

    def snapshot(self, active_sessions: int) -> dict[str, Any]:
        with self._lock:
            data = asdict(self._counts)
            events = [dict(ev, reason_codes=list(ev["reason_codes"])) for ev in self._events]
            persistence_status = self._persistence_status
        data["active_sessions"] = active_sessions
        data["events"] = events
        data["persistence_status"] = persistence_status
        return data
