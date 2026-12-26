"""Focused unit & concurrency tests for Milestone 2 Step 2.2 (TTL Session Store)."""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.store.base import SessionRecord, SessionStore  # noqa: E402
from pdp.app.store.memory_ttl import InMemoryTTLSessionStore  # noqa: E402


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def test_crud_and_interface_compliance():
    store = InMemoryTTLSessionStore()
    assert isinstance(store, SessionStore)
    assert store.maxsize == 10000
    assert store.ttl_seconds == 1800

    rec = store.create("sid-1", "hash-abc")
    assert rec.sid == "sid-1"
    assert rec.client_hash == "hash-abc"
    assert store.size() == 1

    fetched = store.get("sid-1")
    assert fetched is not None
    assert fetched.req_count == 0

    updated = store.update("sid-1", lambda r: setattr(r, "req_count", r.req_count + 1))
    assert updated is not None
    assert updated.req_count == 1

    assert store.delete("sid-1") is True
    assert store.delete("sid-1") is False
    assert store.get("sid-1") is None


def test_ttl_expiration_and_expired_handling():
    clock = FakeClock()
    store = InMemoryTTLSessionStore(maxsize=100, ttl_seconds=1800, timer=clock)
    store.create("sid-exp", "hash-1")
    assert store.get("sid-exp") is not None

    clock.advance(1799.0)
    assert store.get("sid-exp") is not None

    clock.advance(2.0)  # total 1801s > 1800s TTL
    assert store.get("sid-exp") is None
    assert store.update("sid-exp", lambda r: setattr(r, "req_count", 99)) is None
    assert store.size() == 0


def test_lru_eviction_at_max_capacity():
    clock = FakeClock()
    store = InMemoryTTLSessionStore(maxsize=3, ttl_seconds=1800, timer=clock)
    store.create("s1", "h1")
    store.create("s2", "h2")
    store.create("s3", "h3")

    # Touch s1 so s2 becomes least-recently-used
    assert store.get("s1") is not None
    store.create("s4", "h4")

    assert store.size() == 3
    assert store.get("s2") is None  # LRU evicted
    assert store.get("s1") is not None
    assert store.get("s3") is not None
    assert store.get("s4") is not None


def test_malformed_and_missing_sessions_safe():
    store = InMemoryTTLSessionStore()
    for bad_sid in [None, "", "bad\nsid", "x" * 129]:
        assert store.get(bad_sid) is None  # type: ignore[arg-type]
        assert store.update(bad_sid, lambda r: None) is None  # type: ignore[arg-type]
        assert store.delete(bad_sid) is False  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        store.create("", "hash-1")


def test_rotate_invalidates_old_session():
    store = InMemoryTTLSessionStore()
    store.create("old-sid", "hash-1")
    new_rec = store.rotate("old-sid", "new-sid", "hash-1")
    assert new_rec.sid == "new-sid"
    assert store.get("old-sid") is None
    assert store.get("new-sid") is not None


def test_concurrent_reads_writes_and_atomic_updates():
    store = InMemoryTTLSessionStore(maxsize=10000, ttl_seconds=1800)
    store.create("hot-sid", "hash-hot")

    def increment_worker(_: int) -> None:
        for _ in range(100):
            store.update("hot-sid", lambda r: setattr(r, "req_count", r.req_count + 1))
            _ = store.get("hot-sid")

    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(increment_worker, range(16)))

    final = store.get("hot-sid")
    assert final is not None
    assert final.req_count == 1600  # zero lost updates under 16-thread contention


def test_privacy_no_raw_ip_fingerprint_or_raw_events():
    fields = set(SessionRecord.__dataclass_fields__.keys())
    forbidden = {"ip", "raw_ip", "user_agent", "fingerprint", "raw_events", "mouse_coords"}
    assert fields.isdisjoint(forbidden)


def test_returned_snapshot_cannot_mutate_store():
    store = InMemoryTTLSessionStore()
    rec = store.create("sid-iso", "hash-iso")
    rec.req_count = 999
    rec.verified = True
    stored = store.get("sid-iso")
    assert stored is not None
    assert stored.req_count == 0
    assert stored.verified is False


def test_mutator_exception_leaves_state_uncorrupted():
    store = InMemoryTTLSessionStore()
    store.create("sid-err", "hash-err")

    def failing_mutator(r: SessionRecord) -> None:
        r.req_count = 42
        r.verified = True
        raise RuntimeError("simulated mid-mutator failure")

    with pytest.raises(RuntimeError, match="simulated mid-mutator failure"):
        store.update("sid-err", failing_mutator)

    stored = store.get("sid-err")
    assert stored is not None
    assert stored.req_count == 0
    assert stored.verified is False
