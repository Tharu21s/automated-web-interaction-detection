"""Unmodified SSR Sample Application (Flask + Jinja2).

Intentionally contains zero bot-detection, CAPTCHA, or middleware logic.
"""

import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

from flask import Flask, Response, jsonify, render_template, request

try:
    from ssr_app.pdf_export import build_pdf_report, build_txt_report
except ImportError:
    from pdf_export import build_pdf_report, build_txt_report

app = Flask(__name__)

_PDP_METRICS_URL = os.environ.get("PDP_METRICS_URL", "http://pdp-service:8000/_mw/api/v1/metrics")
_PDP_CLEAR_EVENTS_URL = os.environ.get(
    "PDP_CLEAR_EVENTS_URL", "http://pdp-service:8000/_mw/api/v1/metrics/clear-events"
)
_PDP_RESET_URL = os.environ.get("PDP_RESET_URL", "http://pdp-service:8000/_mw/api/v1/metrics/reset")
_PDP_HEALTH_URL = os.environ.get("PDP_HEALTH_URL", "http://pdp-service:8000/healthz")
_PDP_TIMEOUT_SECONDS = 0.5
_RAW_METRICS_TOKEN = os.environ.get("PDP_METRICS_TOKEN", "")
_DASHBOARD_CSRF_SECRET = (
    hmac.new(_RAW_METRICS_TOKEN.encode("utf-8"), b"dashboard-csrf-key-v1", hashlib.sha256).digest()
    if _RAW_METRICS_TOKEN
    else secrets.token_bytes(32)
)
_ALLOWED_DASHBOARD_ORIGINS = frozenset({"http://127.0.0.1:5000", "http://localhost:5000"})

_ALLOWED_METRIC_KEYS = (
    "requests_total",
    "allow_count",
    "verify_count",
    "block_count",
    "evaluate_timeouts",
    "telemetry_accepted",
    "telemetry_rejected",
    "trap_shadow_hits",
    "challenge_served",
    "challenge_verified",
    "challenge_failed",
    "challenge_expired",
    "challenge_replay_rejected",
    "challenge_rate_limited",
    "rule_automated_ua",
    "rule_rolling_get_burst",
    "rule_high_post_cadence",
    "rule_no_telemetry",
    "rule_instant_submission",
    "sessions_created",
    "active_sessions",
)


def _validate_pdp_payload(raw: Any) -> tuple[dict[str, int], list[dict[str, Any]], str] | None:
    if not isinstance(raw, dict):
        return None
    metrics: dict[str, int] = {}
    for key in _ALLOWED_METRIC_KEYS:
        val = raw.get(key)
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            return None
        metrics[key] = val

    raw_events = raw.get("events", [])
    if not isinstance(raw_events, list):
        return None
    events: list[dict[str, Any]] = []
    for item in raw_events[:50]:
        if not isinstance(item, dict):
            return None
        ts_utc = item.get("ts_utc")
        event_type = item.get("event_type")
        decision = item.get("decision")
        method = item.get("method")
        reason_codes = item.get("reason_codes")
        event_id = item.get("event_id")
        risk_score = item.get("risk_score")
        pdp_status = item.get("pdp_status")
        if not all(isinstance(x, str) for x in (ts_utc, event_type, decision, method)):
            return None
        if not isinstance(reason_codes, list) or not all(isinstance(c, str) for c in reason_codes):
            return None
        if event_id is not None and (isinstance(event_id, bool) or not isinstance(event_id, int)):
            return None
        if risk_score is not None and (
            isinstance(risk_score, bool) or not isinstance(risk_score, (int, float))
        ):
            return None
        if pdp_status is not None and (isinstance(pdp_status, bool) or not isinstance(pdp_status, int)):
            return None
        events.append(
            {
                "event_id": event_id,
                "ts_utc": ts_utc,
                "event_type": event_type,
                "decision": decision,
                "reason_codes": list(reason_codes),
                "method": method,
                "risk_score": round(float(risk_score), 4) if risk_score is not None else None,
                "pdp_status": pdp_status,
            }
        )
    raw_persistence = raw.get("persistence_status", "disabled")
    if raw_persistence not in ("healthy", "degraded", "disabled"):
        return None
    return metrics, events, raw_persistence


def _fetch_pdp_summary() -> dict[str, Any]:
    token = os.environ.get("PDP_METRICS_TOKEN", "")
    headers = {"X-Internal-Metrics-Token": token} if token else {}

    pdp_health = "unreachable"
    try:
        h_req = urllib.request.Request(_PDP_HEALTH_URL, method="GET")
        with urllib.request.urlopen(h_req, timeout=_PDP_TIMEOUT_SECONDS) as h_resp:
            if h_resp.status == 200:
                pdp_health = "ok"
            else:
                pdp_health = "unhealthy"
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        pdp_health = "unreachable"

    try:
        m_req = urllib.request.Request(_PDP_METRICS_URL, headers=headers, method="GET")
        with urllib.request.urlopen(m_req, timeout=_PDP_TIMEOUT_SECONDS) as m_resp:
            if m_resp.status != 200:
                return {
                    "status": "degraded",
                    "pdp_health": pdp_health,
                    "ssr_health": "ok",
                    "persistence_status": "degraded",
                    "metrics": None,
                    "events": [],
                    "error": "PDP metrics unavailable",
                }
            payload = json.loads(m_resp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, OSError):
        return {
            "status": "degraded",
            "pdp_health": pdp_health,
            "ssr_health": "ok",
            "persistence_status": "degraded",
            "metrics": None,
            "events": [],
            "error": "PDP metrics unavailable",
        }

    validated = _validate_pdp_payload(payload)
    if validated is None:
        return {
            "status": "degraded",
            "pdp_health": pdp_health,
            "ssr_health": "ok",
            "persistence_status": "degraded",
            "metrics": None,
            "events": [],
            "error": "Invalid PDP metrics response",
        }

    metrics, events, persistence_status = validated
    return {
        "status": "ok",
        "pdp_health": pdp_health,
        "ssr_health": "ok",
        "persistence_status": persistence_status,
        "metrics": metrics,
        "events": events,
    }

ITEMS = [
    {"id": 1, "name": "Wireless Keyboard", "category": "Peripherals"},
    {"id": 2, "name": "Ergonomic Mouse", "category": "Peripherals"},
    {"id": 3, "name": "USB-C Hub", "category": "Accessories"},
    {"id": 4, "name": "Monitor Stand", "category": "Workspace"},
]


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok", "service": "ssr-app"}), 200


def _mint_dashboard_csrf(ttl_seconds: int = 7200) -> str:
    nonce = secrets.token_hex(8)
    exp = int(time.time()) + ttl_seconds
    payload = f"{nonce}|{exp}".encode("ascii")
    sig = hmac.new(_DASHBOARD_CSRF_SECRET, payload, hashlib.sha256).hexdigest()[:24]
    return f"{nonce}.{exp}.{sig}"


def _verify_dashboard_csrf(token: str | None) -> bool:
    if not token:
        return False
    parts = token.strip().split(".")
    if len(parts) != 3:
        return False
    nonce, exp_str, sig = parts
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    expected = hmac.new(
        _DASHBOARD_CSRF_SECRET, f"{nonce}|{exp}".encode("ascii"), hashlib.sha256
    ).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected):
        return False
    return int(time.time()) < exp


def _validate_dashboard_origin() -> bool:
    origin = request.headers.get("Origin", "").strip()
    referer = request.headers.get("Referer", "").strip()
    raw = origin or referer
    if not raw:
        return False
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    normalized = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    return normalized in _ALLOWED_DASHBOARD_ORIGINS


def _post_pdp_action(target_url: str) -> tuple[bool, int]:
    token = os.environ.get("PDP_METRICS_TOKEN", "")
    headers = {"X-Internal-Metrics-Token": token} if token else {}
    req = urllib.request.Request(target_url, data=b"", headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=_PDP_TIMEOUT_SECONDS) as resp:
            return resp.status == 200, resp.status
    except urllib.error.HTTPError as exc:
        return False, 503 if exc.code == 503 else 502
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return False, 503


@app.get("/dashboard")
def dashboard():
    summary = _fetch_pdp_summary()
    return render_template("dashboard.html", summary=summary, csrf_token=_mint_dashboard_csrf()), 200


@app.get("/api/dashboard/summary")
def dashboard_summary():
    return jsonify(_fetch_pdp_summary()), 200


@app.get("/api/dashboard/export")
def dashboard_export():
    fmt = request.args.get("format", "txt").strip().lower()
    summary = _fetch_pdp_summary()
    if summary.get("status") != "ok":
        return jsonify({"status": "error", "detail": "PDP metrics unavailable for export"}), 503
    events = summary.get("events") or []
    if fmt == "pdf":
        data = build_pdf_report(events)
        return Response(
            data,
            status=200,
            mimetype="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="security-events.pdf"'},
        )
    if fmt == "txt":
        data = build_txt_report(events)
        return Response(
            data,
            status=200,
            mimetype="text/plain; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="security-events.txt"'},
        )
    return jsonify({"status": "error", "detail": "Unsupported export format"}), 400


@app.post("/api/dashboard/events/clear")
def dashboard_clear_events():
    if not _validate_dashboard_origin():
        return jsonify({"status": "error", "detail": "Origin validation failed"}), 403
    if not _verify_dashboard_csrf(request.headers.get("X-Dashboard-CSRF")):
        return jsonify({"status": "error", "detail": "Invalid or expired CSRF token"}), 403
    ok, code = _post_pdp_action(_PDP_CLEAR_EVENTS_URL)
    if not ok:
        return jsonify({"status": "error", "detail": "Failed to clear persisted events"}), code
    return jsonify({"status": "ok"}), 200


@app.post("/api/dashboard/reset")
def dashboard_reset_stats():
    if not _validate_dashboard_origin():
        return jsonify({"status": "error", "detail": "Origin validation failed"}), 403
    if not _verify_dashboard_csrf(request.headers.get("X-Dashboard-CSRF")):
        return jsonify({"status": "error", "detail": "Invalid or expired CSRF token"}), 403
    ok, code = _post_pdp_action(_PDP_RESET_URL)
    if not ok:
        return jsonify({"status": "error", "detail": "Failed to reset dashboard statistics"}), code
    return jsonify({"status": "ok"}), 200


@app.get("/")
def index():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    message = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        if username:
            message = f"Signed in as {username} (demo)"
        else:
            message = "Username is required."
    return render_template("login.html", message=message)


@app.get("/search")
def search():
    query = request.args.get("q", "").strip().lower()
    results = [item for item in ITEMS if query in item["name"].lower()] if query else ITEMS
    return render_template("search.html", query=query, results=results)


@app.route("/contact", methods=["GET", "POST"])
def contact():
    submitted = False
    sender = ""
    if request.method == "POST":
        sender = request.form.get("name", "").strip()
        submitted = True
    return render_template("contact.html", submitted=submitted, sender=sender)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
