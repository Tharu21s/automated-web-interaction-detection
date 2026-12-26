"""Independent validation of risk-engine decisions and 14 collector.js VM scenarios."""

import json
import re
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.config import PDPSettings  # noqa: E402
from pdp.app.main import create_app  # noqa: E402
from pdp.app.risk.engine import RiskEvaluationInput, RuleBasedRiskEngine  # noqa: E402
from pdp.app.risk.features import CoarseTelemetrySummary  # noqa: E402
from pdp.app.store.memory_ttl import InMemoryTTLSessionStore  # noqa: E402

SECRET = "validation-secret-key-32bytes-min-123"
COLLECTOR_PATH = REPO_ROOT / "pdp" / "app" / "static" / "collector.js"


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, sec: float) -> None:
        self.now += sec


def run_risk_engine_table() -> list[dict]:
    engine = RuleBasedRiskEngine()
    rows = []

    def _rec(name: str, summary_desc: str, inp: RiskEvaluationInput) -> None:
        dec = engine.evaluate(inp)
        rows.append({
            "scenario": name,
            "telemetry": summary_desc,
            "risk_score": dec.risk_score,
            "triggered_rules": list(dec.reason_codes),
            "decision": dec.decision,
        })

    mouse_s = CoarseTelemetrySummary(
        vel_var=0.42, curv_ent=1.18, pause_ratio=0.23,
        scroll_cadence=0.8, key_int_var=120.5, evt_count=48, dwell_ms=3400,
    )
    kbd_s = CoarseTelemetrySummary(
        vel_var=0.0, curv_ent=0.0, pause_ratio=0.35,
        scroll_cadence=0.0, key_int_var=145.0, evt_count=22, dwell_ms=4200,
    )
    scroll_s = CoarseTelemetrySummary(
        vel_var=0.0, curv_ent=0.0, pause_ratio=0.40,
        scroll_cadence=2.4, key_int_var=0.0, evt_count=16, dwell_ms=5000,
    )
    short_s = CoarseTelemetrySummary(
        vel_var=0.1, curv_ent=0.5, pause_ratio=0.0,
        scroll_cadence=0.0, key_int_var=0.0, evt_count=5, dwell_ms=100,
    )
    long_s = CoarseTelemetrySummary(
        vel_var=0.35, curv_ent=1.4, pause_ratio=0.55,
        scroll_cadence=0.5, key_int_var=300.0, evt_count=200, dwell_ms=120000,
    )

    _rec("Conventional mouse user", "7-field mouse+key+scroll (dwell=3400ms)",
         RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=mouse_s))
    _rec("Keyboard-only user", "vel_var=0, curv_ent=0, key_int_var=145 (dwell=4200ms)",
         RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=kbd_s))
    _rec("Scroll-only user", "vel_var=0, curv_ent=0, scroll_cadence=2.4 (dwell=5000ms)",
         RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=scroll_s))
    _rec("Session without telemetry (early)", "summary=None, req_count=2, rps=0.2",
         RiskEvaluationInput(req_count=2, window_seconds=10.0, summary=None))
    _rec("Delayed telemetry (normal pace)", "summary=None, req_count=3, rps=0.3",
         RiskEvaluationInput(req_count=3, window_seconds=10.0, summary=None))
    _rec("Delayed telemetry (fast burst)", "summary=None, req_count=3, rps=3.0",
         RiskEvaluationInput(req_count=3, window_seconds=1.0, summary=None))
    _rec("Short session (<300ms)", "dwell=100ms, evt=5, rps=0.5",
         RiskEvaluationInput(req_count=1, window_seconds=2.0, summary=short_s))
    _rec("Long session (2 min)", "dwell=120000ms, evt=200, rps=0.1",
         RiskEvaluationInput(req_count=12, window_seconds=120.0, summary=long_s))
    _rec("Repeated requests (normal telemetry)", "mouse_s, req_count=15, rps=3.0",
         RiskEvaluationInput(req_count=15, window_seconds=5.0, summary=mouse_s))

    # HTTP-level scenarios (invalid telemetry, expired session, rotated session)
    clock = FakeClock()
    store = InMemoryTTLSessionStore(maxsize=100, ttl_seconds=60, timer=clock)
    cfg = PDPSettings(
        hmac_secret=SECRET,
        allowed_origins=["http://127.0.0.1:8080"],
        trusted_proxy_cidrs=["127.0.0.1/32"],
        session_ttl_seconds=60,
    )
    client = TestClient(create_app(settings=cfg, store=store))

    # Invalid telemetry
    tok_inv = client.post("/_mw/api/v1/session/init").json()["session_token"]
    client.post("/_mw/api/v1/telemetry", json={"window_ms": 1000, "summary": {"vel_var": 0.1}},
                headers={"X-Session-Token": tok_inv})
    r_inv = client.post("/api/v1/evaluate", headers={"X-Session-Token": tok_inv, "User-Agent": "Mozilla/5.0"})
    rows.append({
        "scenario": "Invalid telemetry (1st eval)",
        "telemetry": "rejected_invalid (summary=None, req=1)",
        "risk_score": r_inv.json()["risk_score"],
        "triggered_rules": r_inv.json()["reason_codes"],
        "decision": r_inv.json()["decision"],
    })

    # Expired session
    clock.advance(61.0)
    r_exp_api = client.post("/api/v1/evaluate", headers={"X-Session-Token": tok_inv, "User-Agent": "Mozilla/5.0"})
    rows.append({
        "scenario": "Expired API session",
        "telemetry": "N/A (token expired -> HTTP 401)",
        "risk_score": None,
        "triggered_rules": ["EXPIRED_API_TOKEN"],
        "decision": f"HTTP_{r_exp_api.status_code}",
    })

    # Rotated session via /_mw/challenge/verify
    r_ch = client.get("/_mw/challenge?next=/login")
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', r_ch.text).group(1)
    client.post("/_mw/challenge/verify",
                data={"csrf_token": csrf, "human_confirm": "1", "next": "/login"},
                headers={"Origin": "http://127.0.0.1:8080"}, follow_redirects=False)
    r_rot = client.post("/api/v1/evaluate", headers={"User-Agent": "Mozilla/5.0"})
    rows.append({
        "scenario": "Rotated verified session",
        "telemetry": "summary=None, verified=True",
        "risk_score": r_rot.json()["risk_score"],
        "triggered_rules": r_rot.json()["reason_codes"],
        "decision": r_rot.json()["decision"],
    })
    return rows


def run_14_collector_vm_scenarios() -> list[dict]:
    js = f"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync({json.dumps(str(COLLECTOR_PATH))}, "utf8");

function runCase(fn) {{
  const listeners = {{}};
  const intervals = [];
  const fetchCalls = [];
  const beaconCalls = [];
  let fakeNow = 1000;
  let fetchMode = "ok"; // "ok" | "401_then_ok" | "fail"
  let telCount = 0;

  const ctx = {{
    performance: {{ now: () => fakeNow }},
    Math, Number, Array, Object, JSON, String, Boolean,
    Blob: class Blob {{ constructor(parts, opts) {{ this.parts = parts; this.opts = opts; }} }},
    document: {{
      visibilityState: "visible",
      addEventListener: (ev, cb, opts) => {{
        if (!listeners[ev]) listeners[ev] = [];
        listeners[ev].push({{ cb, opts }});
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
      if (fetchMode === "fail") return Promise.reject(new Error("net error"));
      if (fetchMode === "401_then_ok" && url.includes("/telemetry")) {{
        telCount += 1;
        if (telCount === 1) return Promise.resolve({{ status: 401, ok: false }});
      }}
      return Promise.resolve({{ status: 200, ok: true }});
    }},
    setInterval: (cb, ms) => {{ intervals.push({{ cb, ms }}); return intervals.length; }},
  }};
  ctx.window = ctx; ctx.globalThis = ctx;
  vm.createContext(ctx);
  const emit = (ev, payload) => {{ for (const l of (listeners[ev] || [])) l.cb(payload); }};
  const setNow = (v) => {{ fakeNow = v; }};
  const setFetchMode = (m) => {{ fetchMode = m; }};
  return fn({{ ctx, emit, setNow, intervals, fetchCalls, beaconCalls, listeners, setFetchMode }});
}}

const results = [];

// 1. Mouse + keyboard
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  setNow(1100); emit("pointermove", {{ clientX: 10, clientY: 20 }});
  setNow(1250); emit("pointermove", {{ clientX: 40, clientY: 35 }});
  setNow(1400); emit("pointermove", {{ clientX: 65, clientY: 80 }});
  setNow(1600); emit("keydown", {{ key: "a" }});
  setNow(1850); emit("keydown", {{ key: "b" }});
  setNow(2000); emit("submit", {{}});
  const s = beaconCalls[0].body.summary;
  return {{ id: 1, name: "Mouse+keyboard", sent: beaconCalls.length, ok: s.vel_var > 0 && s.key_int_var >= 0 && s.evt_count === 5 }};
}}));

// 2. Keyboard-only
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  setNow(1300); emit("keydown", {{}});
  setNow(1700); emit("keydown", {{}});
  setNow(2300); emit("keydown", {{}});
  setNow(2500); emit("submit", {{}});
  const s = beaconCalls[0].body.summary;
  return {{ id: 2, name: "Keyboard-only", sent: beaconCalls.length, ok: s.vel_var === 0 && s.curv_ent === 0 && s.key_int_var > 0 }};
}}));

// 3. Scroll-only
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  setNow(1200); emit("scroll", {{}});
  setNow(1500); emit("scroll", {{}});
  setNow(2000); emit("submit", {{}});
  const s = beaconCalls[0].body.summary;
  return {{ id: 3, name: "Scroll-only", sent: beaconCalls.length, ok: s.scroll_cadence > 0 && s.vel_var === 0 }};
}}));

// 4. No pointer activity (focus/submit minimal)
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  setNow(2200); emit("keydown", {{}});
  setNow(2500); emit("submit", {{}});
  const s = beaconCalls[0].body.summary;
  return {{ id: 4, name: "No pointer activity", sent: beaconCalls.length, ok: s.vel_var === 0 && s.curv_ent === 0 && s.evt_count === 1 }};
}}));

// 5. Minimal interaction (1 event)
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  setNow(1200); emit("keydown", {{}});
  setNow(1300); emit("submit", {{}});
  const s = beaconCalls[0].body.summary;
  return {{ id: 5, name: "Minimal interaction", sent: beaconCalls.length, ok: s.evt_count === 1 && s.dwell_ms === 300 }};
}}));

// 6. Rapid repeated interactions (>256 events -> bounded)
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  for (let i = 0; i < 400; i++) {{
    setNow(1000 + i * 5);
    emit("pointermove", {{ clientX: i, clientY: i % 50 }});
  }}
  setNow(4000); emit("submit", {{}});
  const s = beaconCalls[0].body.summary;
  return {{ id: 6, name: "Rapid 400 events", sent: beaconCalls.length, ok: s.evt_count === 400 && isFinite(s.vel_var) }};
}}));

// 7. Long browsing session (multiple periodic flushes)
Promise.resolve().then(async () => {{
  const r7 = await runCase(async ({{ ctx, emit, setNow, intervals, fetchCalls }}) => {{
    ctx.navigator.sendBeacon = undefined;
    vm.runInContext(code, ctx);
    setNow(2500); emit("keydown", {{}});
    intervals[0].cb();
    await new Promise(r => setTimeout(r, 15));
    setNow(8000); emit("scroll", {{}});
    intervals[0].cb();
    await new Promise(r => setTimeout(r, 15));
    return {{ id: 7, name: "Long session flushes", sent: fetchCalls.length, ok: fetchCalls.length === 2 }};
  }});
  results.push(r7);

  // 14. Repeated telemetry submissions reset raw buffers
  const r14 = await runCase(async ({{ ctx, emit, setNow, intervals, fetchCalls }}) => {{
    ctx.navigator.sendBeacon = undefined;
    vm.runInContext(code, ctx);
    setNow(2200); emit("keydown", {{}});
    intervals[0].cb();
    await new Promise(r => setTimeout(r, 15));
    setNow(3200); intervals[0].cb(); // empty window -> must NOT re-send old event
    setNow(4200); emit("keydown", {{}});
    setNow(4500); intervals[0].cb();
    await new Promise(r => setTimeout(r, 15));
    return {{ id: 14, name: "Repeated flushes reset", sent: fetchCalls.length, ok: fetchCalls.length === 2 }};
  }});
  results.push(r14);
  results.sort((a, b) => a.id - b.id);
  console.log(JSON.stringify(results));
}});

// 8. Hidden and restored tab
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  setNow(1400); emit("keydown", {{}});
  ctx.document.visibilityState = "hidden";
  setNow(1800); emit("visibilitychange", {{}});
  ctx.document.visibilityState = "visible";
  setNow(2200); emit("visibilitychange", {{}}); // visible should NOT flush empty
  setNow(2600); emit("scroll", {{}});
  ctx.document.visibilityState = "hidden";
  setNow(2900); emit("visibilitychange", {{}});
  return {{ id: 8, name: "Hidden/restored tab", sent: beaconCalls.length, ok: beaconCalls.length === 2 }};
}}));

// 9. Form submission
results.push(runCase(({{ ctx, emit, setNow, beaconCalls }}) => {{
  vm.runInContext(code, ctx);
  setNow(1500); emit("keydown", {{}});
  setNow(1900); emit("submit", {{}});
  return {{ id: 9, name: "Form submission", sent: beaconCalls.length, ok: beaconCalls[0].url === "/_mw/api/v1/telemetry" }};
}}));

// 10. Navigation/closure (visibilitychange hidden fallback to fetch when sendBeacon missing)
results.push(runCase(({{ ctx, emit, setNow, fetchCalls }}) => {{
  ctx.navigator.sendBeacon = undefined;
  vm.runInContext(code, ctx);
  setNow(1500); emit("keydown", {{}});
  ctx.document.visibilityState = "hidden";
  setNow(1800); emit("visibilitychange", {{}});
  return {{ id: 10, name: "Closure fetch keepalive", sent: fetchCalls.length, ok: fetchCalls[0].opts.keepalive === true }};
}}));

// 11. Network failure
results.push(runCase(({{ ctx, emit, setNow, intervals, fetchCalls, setFetchMode }}) => {{
  ctx.navigator.sendBeacon = undefined;
  setFetchMode("fail");
  vm.runInContext(code, ctx);
  setNow(2500); emit("keydown", {{}});
  intervals[0].cb();
  return {{ id: 11, name: "Network failure safe", sent: fetchCalls.length, ok: fetchCalls.length === 1 }};
}}));

// 12. Expired session 401 -> session/init recovery
Promise.resolve().then(async () => {{
  const r12 = await runCase(async ({{ ctx, emit, setNow, intervals, fetchCalls, setFetchMode }}) => {{
    ctx.navigator.sendBeacon = undefined;
    setFetchMode("401_then_ok");
    vm.runInContext(code, ctx);
    setNow(2500); emit("keydown", {{}});
    intervals[0].cb();
    await new Promise(r => setTimeout(r, 20));
    const urls = fetchCalls.map(c => c.url);
    return {{ id: 12, name: "Expired 401 recovery", sent: fetchCalls.length, ok: urls.join(",") === "/_mw/api/v1/telemetry,/_mw/api/v1/session/init,/_mw/api/v1/telemetry" }};
  }});
  results.push(r12);

  // 13. Duplicate initialization
  results.push(runCase(({{ ctx, listeners, intervals }}) => {{
    vm.runInContext(code, ctx);
    vm.runInContext(code, ctx);
    return {{ id: 13, name: "Duplicate init guard", sent: 0, ok: listeners.keydown.length === 1 && intervals.length === 1 }};
  }}));
}});
"""
    proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True)
    return json.loads(proc.stdout.strip())


if __name__ == "__main__":
    print("=== RISK ENGINE DECISION TABLE ===")
    for r in run_risk_engine_table():
        print(json.dumps(r))
    print("\n=== 14 COLLECTOR VM SCENARIOS ===")
    for c in run_14_collector_vm_scenarios():
        print(json.dumps(c))
