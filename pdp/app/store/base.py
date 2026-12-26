"""Abstract SessionStore interface and ephemeral SessionRecord model."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal

TelemetryStatus = Literal["pending", "received", "rejected_invalid"]


@dataclass
class SessionRecord:
    """Ephemeral session evidence record (zero raw IP, zero fingerprints, zero raw events)."""

    sid: str
    client_hash: str
    created_at: float
    last_seen: float
    req_count: int = 0
    error_4xx_count: int = 0
    risk_score: float = 0.0
    verified: bool = False
    revoked: bool = False
    telemetry_status: TelemetryStatus = "pending"
    trap_shadow_hits: int = 0
    latest_summary: dict[str, float | int] | None = None
    get_req_timestamps: list[float] = field(default_factory=list)
    challenge_get_timestamps: list[float] = field(default_factory=list)
    challenge_fail_timestamps: list[float] = field(default_factory=list)

    def snapshot(self) -> "SessionRecord":
        """Return an isolated copy so callers cannot mutate store state outside the lock."""
        copied_summary = dict(self.latest_summary) if self.latest_summary is not None else None
        copied_timestamps = list(self.get_req_timestamps)
        copied_ch_get = list(self.challenge_get_timestamps)
        copied_ch_fail = list(self.challenge_fail_timestamps)
        return replace(
            self,
            latest_summary=copied_summary,
            get_req_timestamps=copied_timestamps,
            challenge_get_timestamps=copied_ch_get,
            challenge_fail_timestamps=copied_ch_fail,
        )


class SessionStore(ABC):
    """Abstract interface for ephemeral session storage (in-memory TTL or Redis adapter)."""

    @abstractmethod
    def create(self, sid: str, client_hash: str) -> SessionRecord:
        """Create and store a new ephemeral session record."""

    @abstractmethod
    def get(self, sid: str) -> SessionRecord | None:
        """Retrieve a snapshot of an active session, or None if missing/expired."""

    @abstractmethod
    def update(
        self,
        sid: str,
        mutator: Callable[[SessionRecord], None],
    ) -> SessionRecord | None:
        """Atomically mutate an active session and return the updated snapshot."""

    @abstractmethod
    def rotate(self, old_sid: str, new_sid: str, client_hash: str) -> SessionRecord:
        """Atomically invalidate ``old_sid`` and create ``new_sid``."""

    @abstractmethod
    def rotate_if_present(
        self,
        old_sid: str,
        new_sid: str,
        client_hash: str,
        *,
        verified: bool = False,
    ) -> SessionRecord | None:
        """Atomically consume active ``old_sid`` and create ``new_sid``, or return None.

        Note: In-process store implementations provide atomicity only within a single
        worker process. Multi-worker deployments require a shared atomic backend (e.g. Redis).
        """

    @abstractmethod
    def delete(self, sid: str) -> bool:
        """Delete an ephemeral session record. Returns True if it existed."""

    @abstractmethod
    def size(self) -> int:
        """Return the current number of active cached sessions."""
