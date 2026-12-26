"""Focused tests for Milestone 3 Step 3.2 (collector.js & GET /_mw/collector.js)."""

import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.config import PDPSettings  # noqa: E402
from pdp.app.main import create_app  # noqa: E402

SECRET = "test-super-secret-key-32bytes-min-9x"
COLLECTOR_PATH = REPO_ROOT / "pdp" / "app" / "static" / "collector.js"


def _make_client() -> TestClient:
    cfg = PDPSettings(
        hmac_secret=SECRET,
        allowed_origins=["http://127.0.0.1:8080"],
        trusted_proxy_cidrs=["127.0.0.1/32"],
    )
    return TestClient(create_app(settings=cfg))


def _run_collector_sim(sim_js: str) -> dict:
    harness = f"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync({json.dumps(str(COLLECTOR_PATH))}, "utf8");

const listeners = {{}};
const intervals = [];
const fetchCalls = [];
const beaconCalls = [];
let fakeNow = 1000;
let fetchShouldFail = false;

const context = {{
  performance: {{ now: () => fakeNow }},
  Math, Number, Array, Object, JSON, String, Boolean,
  Blob: class Blob {{ constructor(parts, opts) {{ this.parts = parts; this.opts = opts; }} }},
  document: {{
    visibilityState: "visible",
    addEventListener: (ev, fn, opts) => {{
      if (!listeners[ev]) listeners[ev] = [];
      listeners[ev].push({{ fn, opts }});
    }},
  }},
  navigator: {{
    sendBeacon: (url, blob) => {{
      beaconCalls.push({{ url, body: JSON.parse(blob.parts[0]) }});
      return true;
    }},
  }},
  fetch: (url, opts) => {{
    fetchCalls.push({{ url, opts }});
    if (fetchShouldFail) return Promise.reject(new Error("network down"));
    return Promise.resolve({{ status: 200, ok: true }});
  }},
  setInterval: (fn, ms) => {{ intervals.push({{ fn, ms }}); return intervals.length; }},
}};
context.window = context;
context.globalThis = context;
vm.createContext(context);

function emit(ev, payload) {{
  for (const l of (listeners[ev] || [])) l.fn(payload);
}}

{sim_js}
"""
    proc = subprocess.run(
        ["node", "-e", harness],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout.strip())


def test_collector_endpoint_and_no_fingerprinting_apis():
    client = _make_client()
    res = client.get("/_mw/collector.js")
    assert res.status_code == 200
    assert "application/javascript" in res.headers["content-type"]
    js_src = res.text

    for forbidden in (
        "toDataURL",
        "WebGL",
        "AudioContext",
        "localStorage",
        "sessionStorage",
        "document.cookie",
        "ev.key",
        "ev.code",
    ):
        assert forbidden not in js_src


def test_collector_seven_field_payload_and_keyboard_only_to_pdp():
    # 1. Mixed pointer + key + scroll + submit -> valid 7-field payload accepted by PDP
    out_mixed = _run_collector_sim("""
vm.runInContext(code, context);
fakeNow = 1200; emit("pointermove", { clientX: 10, clientY: 10 });
fakeNow = 1350; emit("pointermove", { clientX: 30, clientY: 15 });
fakeNow = 1600; emit("pointermove", { clientX: 45, clientY: 40 });
fakeNow = 1850; emit("scroll", {});
fakeNow = 2100; emit("keydown", { key: "SecretChar", target: { value: "Password123" } });
fakeNow = 2350; emit("keydown", { key: "Enter" });
fakeNow = 2500; emit("submit", {});
console.log(JSON.stringify({ beaconCalls, fetchCalls, listenerCounts: Object.fromEntries(Object.entries(listeners).map(([k, v]) => [k, v.length])) }));
""")
    assert len(out_mixed["beaconCalls"]) == 1
    payload_mixed = out_mixed["beaconCalls"][0]["body"]
    assert set(payload_mixed.keys()) == {"window_ms", "summary"}
    assert set(payload_mixed["summary"].keys()) == {
        "vel_var",
        "curv_ent",
        "pause_ratio",
        "scroll_cadence",
        "key_int_var",
        "evt_count",
        "dwell_ms",
    }
    raw_dump = json.dumps(payload_mixed)
    assert "SecretChar" not in raw_dump
    assert "Password123" not in raw_dump
    assert payload_mixed["summary"]["evt_count"] == 6
    assert payload_mixed["summary"]["dwell_ms"] == 1500

    # Verify PDP accepts collector output and evaluates ALLOW
    client = _make_client()
    client.post("/_mw/api/v1/session/init", headers={"Origin": "http://127.0.0.1:8080"})
    r_tel = client.post(
        "/_mw/api/v1/telemetry",
        json=payload_mixed,
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert r_tel.status_code == 200

    # 2. Keyboard-only interaction (zero pointer events) -> valid payload & ALLOW
    out_kbd = _run_collector_sim("""
vm.runInContext(code, context);
fakeNow = 1500; emit("keydown", {});
fakeNow = 1800; emit("keydown", {});
fakeNow = 2200; emit("keydown", {});
fakeNow = 2600; emit("submit", {});
console.log(JSON.stringify({ beaconCalls }));
""")
    payload_kbd = out_kbd["beaconCalls"][0]["body"]
    assert payload_kbd["summary"]["vel_var"] == 0.0
    assert payload_kbd["summary"]["curv_ent"] == 0.0
    assert payload_kbd["summary"]["key_int_var"] > 0.0
    assert payload_kbd["summary"]["evt_count"] == 3

    r_kbd = client.post(
        "/_mw/api/v1/telemetry",
        json=payload_kbd,
        headers={"Origin": "http://127.0.0.1:8080"},
    )
    assert r_kbd.status_code == 200
    r_eval = client.post("/api/v1/evaluate", headers={"User-Agent": "Mozilla/5.0"})
    assert r_eval.status_code == 200
    assert r_eval.json()["decision"] == "ALLOW"


def test_collector_empty_observations_network_failure_and_duplicate_init():
    # Empty observations -> 0 submissions; duplicate init -> listeners registered once; fetch failure -> no throw
    out = _run_collector_sim("""
vm.runInContext(code, context);
vm.runInContext(code, context); // duplicate init must be ignored
fakeNow = 2500;
intervals[0].fn(); // 0 events -> must not flush
emit("submit", {}); // 0 events -> must not flush
const emptyCalls = beaconCalls.length + fetchCalls.length;

fetchShouldFail = true;
context.navigator.sendBeacon = undefined; // force fetch path
fakeNow = 3000; emit("keydown", {});
fakeNow = 3500; intervals[0].fn(); // fetch rejects safely without throwing

console.log(JSON.stringify({
  emptyCalls,
  fetchCallsCount: fetchCalls.length,
  keydownListeners: listeners.keydown.length,
  intervalCount: intervals.length
}));
""")
    assert out["emptyCalls"] == 0
    assert out["fetchCallsCount"] == 1
    assert out["keydownListeners"] == 1
    assert out["intervalCount"] == 1
