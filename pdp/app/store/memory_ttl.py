"""Thread-safe in-process bounded TTL session store with LRU eviction."""

import threading
import time
from collections import OrderedDict
from collections.abc import Callable

from pdp.app.store.base import SessionRecord, SessionStore


def _is_valid_sid(sid: str | None) -> bool:
    return isinstance(sid, str) and 1 <= len(sid) <= 128 and sid.isprintable()


class InMemoryTTLSessionStore(SessionStore):
    """Bounded, thread-safe in-memory TTL cache with LRU eviction (stdlib-only)."""

    def __init__(
        self,
        maxsize: int = 10000,
        ttl_seconds: int = 1800,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        if maxsize < 1:
            raise ValueError("maxsize must be >= 1")
        if ttl_seconds < 1:
            raise ValueError("ttl_seconds must be >= 1")

        self.maxsize = maxsize
        self.ttl_seconds = ttl_seconds
        self._lock = threading.RLock()
        self._timer = timer
        # Maps sid -> (expires_at, SessionRecord), ordered from LRU to MRU
        self._entries: OrderedDict[str, tuple[float, SessionRecord]] = OrderedDict()

    def _purge_expired_locked(self, now: float) -> None:
        expired_keys = [k for k, (exp, _) in self._entries.items() if now >= exp]
        for k in expired_keys:
            del self._entries[k]

    def create(self, sid: str, client_hash: str) -> SessionRecord:
        if not _is_valid_sid(sid):
            raise ValueError("Malformed session id")
        now = self._timer()
        expires_at = now + self.ttl_seconds
        record = SessionRecord(
            sid=sid,
            client_hash=client_hash,
            created_at=now,
            last_seen=now,
        )
        with self._lock:
            self._purge_expired_locked(now)
            if sid in self._entries:
                self._entries.move_to_end(sid)
            elif len(self._entries) >= self.maxsize:
                self._entries.popitem(last=False)
            self._entries[sid] = (expires_at, record)
            return record.snapshot()

    def get(self, sid: str) -> SessionRecord | None:
        if not _is_valid_sid(sid):
            return None
        now = self._timer()
        with self._lock:
            item = self._entries.get(sid)
            if item is None:
                return None
            expires_at, record = item
            if now >= expires_at or record.revoked:
                del self._entries[sid]
                return None
            self._entries.move_to_end(sid)
            return record.snapshot()

    def update(
        self,
        sid: str,
        mutator: Callable[[SessionRecord], None],
    ) -> SessionRecord | None:
        if not _is_valid_sid(sid):
            return None
        now = self._timer()
        with self._lock:
            item = self._entries.get(sid)
            if item is None:
                return None
            expires_at, record = item
            if now >= expires_at or record.revoked:
                del self._entries[sid]
                return None
            staged = record.snapshot()
            mutator(staged)
            staged.last_seen = now
            self._entries[sid] = (expires_at, staged)
            self._entries.move_to_end(sid)
            return staged.snapshot()

    def rotate(self, old_sid: str, new_sid: str, client_hash: str) -> SessionRecord:
        if not _is_valid_sid(new_sid):
            raise ValueError("Malformed new session id")
        with self._lock:
            if _is_valid_sid(old_sid):
                self._entries.pop(old_sid, None)
            return self.create(new_sid, client_hash)

    def rotate_if_present(
        self,
        old_sid: str,
        new_sid: str,
        client_hash: str,
        *,
        verified: bool = False,
    ) -> SessionRecord | None:
        if not _is_valid_sid(old_sid) or not _is_valid_sid(new_sid):
            return None
        now = self._timer()
        with self._lock:
            item = self._entries.get(old_sid)
            if item is None:
                return None
            expires_at, old_record = item
            if now >= expires_at or old_record.revoked:
                del self._entries[old_sid]
                return None
            del self._entries[old_sid]
            new_record = self.create(new_sid, client_hash)
            if verified:
                def _set_verified(rec: SessionRecord) -> None:
                    rec.verified = True
                updated = self.update(new_sid, _set_verified)
                return updated if updated is not None else new_record
            return new_record

    def delete(self, sid: str) -> bool:
        if not _is_valid_sid(sid):
            return False
        with self._lock:
            return self._entries.pop(sid, None) is not None

    def size(self) -> int:
        now = self._timer()
        with self._lock:
            self._purge_expired_locked(now)
            return len(self._entries)
