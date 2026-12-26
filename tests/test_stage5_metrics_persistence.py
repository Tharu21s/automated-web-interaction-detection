"""Stage 5 tests for SQLite-backed persistent metrics, fallback, privacy, and dashboard display."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from werkzeug.serving import make_server

from pdp.app.config import PDPSettings
from pdp.app.main import create_app
from pdp.app.metrics import EVENT_BUFFER_MAXLEN, AggregateMetrics
from ssr_app.app import app as ssr_flask_app

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
VALIDATION_DIR = Path(__file__).resolve().parents[1] / "experiments" / "validation"


def test_counters_and_events_survive_reinstantiation_and_exclude_active_sessions(tmp_path: Path) -> None:
    db_file = tmp_path / "metrics.db"
    m1 = AggregateMetrics(db_path=str(db_file))
    m1.inc("requests_total", 3)
    m1.inc("sessions_created", 2)
    m1.record_evaluation(decision="ALLOW", reason_codes=["CLEAN_SESSION"], method="GET")
    m1.record_evaluation(decision="VERIFY", reason_codes=["AUTOMATED_UA"], method="GET")
    m1.record_evaluation(
        decision="BLOCK",
        reason_codes=["AUTOMATED_UA", "ROLLING_GET_BURST_CADENCE"],
        method="GET",
    )
    m1.record_event(
        event_type="challenge_verified",
        decision="ALLOW",
        reason_codes=["CHALLENGE_VERIFIED"],
        method="POST",
        counter_field="challenge_verified",
    )
    snap1 = m1.snapshot(active_sessions=9)
    assert snap1["persistence_status"] == "healthy"
    assert snap1["active_sessions"] == 9
    m1._conn.close()  # type: ignore[union-attr]

    # Re-instantiate on same SQLite file; pass active_sessions=0 to prove it's recalculated dynamically
    m2 = AggregateMetrics(db_path=str(db_file))
    snap2 = m2.snapshot(active_sessions=0)
    assert snap2["persistence_status"] == "healthy"
    assert snap2["requests_total"] == 3
    assert snap2["sessions_created"] == 2
    assert snap2["allow_count"] == 1
    assert snap2["verify_count"] == 1
    assert snap2["block_count"] == 1
    assert snap2["rule_automated_ua"] == 2
    assert snap2["rule_rolling_get_burst"] == 1
    assert snap2["challenge_verified"] == 1
    assert snap2["active_sessions"] == 0
    assert len(snap2["events"]) == 3
    assert [e["decision"] for e in snap2["events"]] == ["VERIFY", "BLOCK", "ALLOW"]
    m2._conn.close()  # type: ignore[union-attr]


def test_only_latest_50_events_survive(tmp_path: Path) -> None:
    db_file = tmp_path / "bounded.db"
    m1 = AggregateMetrics(db_path=str(db_file))
    for i in range(75):
        m1.record_evaluation(
            decision="VERIFY",
            reason_codes=[f"RULE_{i}"],
            method="GET",
        )
    m1._conn.close()  # type: ignore[union-attr]

    m2 = AggregateMetrics(db_path=str(db_file))
    snap = m2.snapshot(active_sessions=0)
    assert snap["verify_count"] == 75
    assert len(snap["events"]) == EVENT_BUFFER_MAXLEN == 50
    assert snap["events"][0]["reason_codes"] == ["RULE_25"]
    assert snap["events"][-1]["reason_codes"] == ["RULE_74"]

    with sqlite3.connect(str(db_file)) as check_conn:
        row_count = check_conn.execute("SELECT COUNT(*) FROM security_events").fetchone()[0]
    assert row_count == 50
    m2._conn.close()  # type: ignore[union-attr]


def test_corrupted_and_unwritable_database_fall_back_gracefully(tmp_path: Path) -> None:
    # 1. Corrupted DB file
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"not-a-valid-sqlite-database-header")
    m_bad = AggregateMetrics(db_path=str(corrupt))
    m_bad.inc("requests_total", 1)
    m_bad.record_evaluation(decision="VERIFY", reason_codes=["AUTOMATED_UA"], method="GET")
    s_bad = m_bad.snapshot(active_sessions=1)
    assert s_bad["persistence_status"] == "degraded"
    assert s_bad["requests_total"] == 1
    assert s_bad["verify_count"] == 1
    assert len(s_bad["events"]) == 1

    # 2. Unwritable DB path (directory path passed as file)
    dir_as_db = tmp_path / "dir_not_file"
    dir_as_db.mkdir()
    m_unw = AggregateMetrics(db_path=str(dir_as_db))
    m_unw.inc("allow_count", 2)
    s_unw = m_unw.snapshot(active_sessions=0)
    assert s_unw["persistence_status"] == "degraded"
    assert s_unw["allow_count"] == 2

    # 3. Disabled by default
    m_dis = AggregateMetrics()
    assert m_dis.snapshot(active_sessions=0)["persistence_status"] == "disabled"


def test_concurrent_sqlite_writes_and_snapshots_consistent(tmp_path: Path) -> None:
    db_file = tmp_path / "concurrent.db"
    m = AggregateMetrics(db_path=str(db_file))

    def _work(i: int) -> None:
        m.record_evaluation(decision="VERIFY", reason_codes=["AUTOMATED_UA"], method="GET")
        _ = m.snapshot(active_sessions=i)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(_work, range(100)))

    snap = m.snapshot(active_sessions=0)
    assert snap["verify_count"] == 100
    assert snap["rule_automated_ua"] == 100
    assert len(snap["events"]) == 50
    assert snap["persistence_status"] == "healthy"
    m._conn.close()  # type: ignore[union-attr]


def test_sqlite_privacy_and_api_compatibility(tmp_path: Path) -> None:
    db_file = tmp_path / "privacy.db"
    app = create_app(
        PDPSettings(
            hmac_secret="test-secret-key-at-least-32-bytes-long-for-stage5",
            trusted_proxy_cidrs=["127.0.0.1/32"],
            cookie_secure=False,
            metrics_db_path=str(db_file),
        )
    )
    client = TestClient(app, client=("127.0.0.1", 50000))
    client.post(
        "/api/v1/evaluate",
        headers={
            "X-Original-Method": "GET",
            "X-Client-IP": "203.0.113.55",
            "User-Agent": "python-httpx/0.28.1",
        },
    )
    m = client.get("/_mw/api/v1/metrics").json()
    assert m["persistence_status"] == "healthy"
    assert m["verify_count"] == 1

    with sqlite3.connect(str(db_file)) as conn:
        counters = conn.execute("SELECT name, value FROM metrics_counters").fetchall()
        events = conn.execute("SELECT ts_utc, event_type, decision, reason_codes_json, method FROM security_events").fetchall()
        assert all(name != "active_sessions" for name, _ in counters)
        dumped = json.dumps({"counters": counters, "events": events})
        assert "203.0.113.55" not in dumped
        assert "python-httpx" not in dumped
        assert "_mw_sid" not in dumped
    app.state.container.metrics._conn.close()


def test_dashboard_displays_healthy_degraded_and_disabled_persistence() -> None:
    if not Path(CHROME_PATH).exists():
        pytest.skip("Google Chrome not installed")

    state = {
        "data": {
            "status": "ok",
            "pdp_health": "ok",
            "ssr_health": "ok",
            "persistence_status": "healthy",
            "metrics": {
                "requests_total": 1,
                "allow_count": 1,
                "verify_count": 0,
                "block_count": 0,
                "evaluate_timeouts": 0,
                "telemetry_accepted": 0,
                "telemetry_rejected": 0,
                "trap_shadow_hits": 0,
                "challenge_served": 0,
                "challenge_verified": 0,
                "challenge_failed": 0,
                "challenge_expired": 0,
                "challenge_replay_rejected": 0,
                "challenge_rate_limited": 0,
                "rule_automated_ua": 0,
                "rule_rolling_get_burst": 0,
                "rule_high_post_cadence": 0,
                "rule_no_telemetry": 0,
                "rule_instant_submission": 0,
                "sessions_created": 1,
                "active_sessions": 1,
            },
            "events": [],
        }
    }

    with patch("ssr_app.app._fetch_pdp_summary", side_effect=lambda: state["data"]):
        srv = make_server("127.0.0.1", 0, ssr_flask_app)
        port = srv.server_port
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            labels = []
            for pstat in ("healthy", "degraded", "disabled"):
                state["data"]["persistence_status"] = pstat
                mjs = (
                    f'const {{chromium}}=require("playwright-core");(async()=>{{'
                    f'const b=await chromium.launch({{executablePath:{json.dumps(CHROME_PATH)},headless:true,args:["--no-sandbox"]}});'
                    f'const p=await b.newPage();await p.goto("http://127.0.0.1:{port}/dashboard",{{waitUntil:"networkidle"}});'
                    f'const txt=await p.textContent("#h-persistence");await b.close();console.log(txt);}})();'
                )
                out = subprocess.check_output(["node", "-e", mjs], cwd=str(VALIDATION_DIR), text=True).strip()
                labels.append(out)
            assert labels == [
                "Persistence: Healthy",
                "Persistence: Degraded",
                "Persistence: Disabled",
            ]
        finally:
            srv.shutdown()
