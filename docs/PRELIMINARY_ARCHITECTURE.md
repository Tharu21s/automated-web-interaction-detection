# System Architecture, Module Responsibilities & API Contracts

> [!NOTE]
> Finalized Phase 0.6 Target Architecture (pending final supervisor/user sign-off before Phase 1). Grounded in **NIST SP 800-207 (PEP/PDP/PA)**, **Arias-Cabarcos et al. (2019)**, and **OWASP** standards.

---

## 1. High-Level Architecture (NGINX PEP + FastAPI PDP)

```mermaid
flowchart LR
    Client["Client Browser\n(Edge JS Collector)"] -->|"1. HTTPS + Ephemeral Token"| NGINX["NGINX Reverse Proxy (PEP)\nauth_request (100ms fail-open)\nScoped sub_filter Injection"]
    NGINX -->|"2. Subrequest /_pdp_evaluate"| PDP["FastAPI Policy Service (PDP)\nRisk Engine + TTL Session Store"]
    Client -->|"3. POST /_mw/api/v1/telemetry\n(7 Coarse Summary Scalars)"| PDP
    PDP -->|"4. Decision: 200 Allow | 401 Verify | 403 Block\n+ Ephemeral HMAC Token"| NGINX
    NGINX -->|"5. Allowed Traffic"| Apps["Unmodified Target Apps\nPhase 1: SSR App | Phase 2: SPA + REST API"]
    PDP -->|"Aggregate Counters Only"| Dash["Read-Only Aggregate Dashboard"]
```

---

## 2. NGINX Fail-Open, Timeout Semantics & Decision Enforcement

### Timeout Semantics (Honest Bounds)
NGINX's `proxy_connect_timeout` bounds TCP connection setup, while `proxy_send_timeout` and `proxy_read_timeout` bound the **interval between successive write/read operations**—they do **not** guarantee a strict total wall-clock cap if an upstream trickles bytes slowly. Because `/api/v1/evaluate` returns a tiny header-only response, we combine:
1. **FastAPI Internal Deadline (`80 ms`):** `asyncio.wait_for(..., timeout=0.08)` inside `/api/v1/evaluate` bounds response latency when offloading synchronous risk evaluation. Because Python thread cancellation does **not** terminate synchronous CPU-bound work already running in a thread, we (a) bound concurrent risk evaluations via an `asyncio.Semaphore` (e.g., max 64 concurrent evaluations), (b) enforce strict bounded input sizes (7 scalar floats/ints, capped header lengths), (c) keep `engine.evaluate()` strictly $O(1)$ arithmetic, and (d) test repeated timeout scenarios. *Fail-open security implication:* Under sustained PDP overload or repeated timeouts, requests fail open (`200 allow-timeout`) to preserve origin availability, temporarily trading bot-filtering coverage for uptime while logging aggregate timeout counters.
2. **NGINX Transport Safety Net:** `proxy_connect_timeout 30ms; proxy_send_timeout 50ms; proxy_read_timeout 100ms;` inside `/_pdp_evaluate`.

### Fail-Open & Verify/Block Routing
By default, NGINX `auth_request` is **fail-closed** (`5xx` or timeout returns `500`). To fail-open **only on infrastructure failures** while strictly enforcing `401 Verify` and `403 Block`:

```nginx
# Protected application routes
location / {
    auth_request /_pdp_evaluate;
    auth_request_set $mw_set_cookie $upstream_http_set_cookie;
    add_header Set-Cookie $mw_set_cookie always;

    # 401 -> Accessible micro-challenge; 403 -> Explicit Block (not intercepted)
    error_page 401 = @step_up_challenge;

    proxy_pass http://origin_app;
}

# Internal PDP subrequest
location = /_pdp_evaluate {
    internal;
    proxy_pass http://pdp_backend/api/v1/evaluate;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
    proxy_set_header X-Original-URI $request_uri;
    proxy_set_header X-Original-Method $request_method;
    proxy_set_header X-Client-IP $remote_addr;

    proxy_connect_timeout 30ms;
    proxy_send_timeout 50ms;
    proxy_read_timeout 100ms;

    # Fail-open ONLY on 5xx / timeout / connection refused
    error_page 500 502 503 504 = @pdp_fail_open;
}

location @pdp_fail_open {
    access_log /var/log/nginx/pdp_fallback.log fallback_counter_fmt; # timestamp + status only, zero PII
    return 200;
}

# Challenge dispatch on 401
location @step_up_challenge {
    # Redirects browser navigation to /_mw/challenge?next=$request_uri (or returns 401 JSON for API/fetch)
    proxy_pass http://pdp_backend/api/v1/challenge/dispatch?next=$request_uri;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
    proxy_set_header Accept $http_accept;
}

# Middleware routes: NO auth_request (prevents redirect loops)
location ^~ /_mw/ {
    proxy_pass http://pdp_backend;
}
```
- **Loop Prevention:** `location ^~ /_mw/` has no `auth_request` directive, so `/_mw/challenge`, `/_mw/challenge/verify`, `/_mw/collector.js`, `/_mw/api/v1/telemetry`, and `/_mw/api/v1/trap/*` never re-trigger evaluation.
- **Restoring Original Resource:** `POST /_mw/challenge/verify` validates the `next` parameter (must be a relative path starting with `/` and not `//` to prevent open redirects), rotates `_mw_sid`, and returns `303 See Other` to `next` (or `200 OK` JSON for SPA `fetch`). NGINX then evaluates `next` with the new `_mw_sid` → PDP returns `200 OK` → origin loads.
- **Explicit Block (`403`):** Not caught by `error_page 401` or `error_page 500..504`, so `403 Forbidden` is always preserved.

---

## 3. HTML Injection Limitations (`sub_filter`) & Phased Integration

### `sub_filter` Technical Constraints
1. **Compressed Responses:** `sub_filter` silently fails on upstream `gzip`/`br` responses. NGINX must send `proxy_set_header Accept-Encoding "";` to the origin (and optionally re-compress outbound with `gzip on;`).
2. **Content Security Policy (CSP):** Strict origin CSP headers block injected inline scripts/styles. We inject an external same-origin script `<script src="/_mw/collector.js" defer></script>`; origins with strict `script-src` policies must permit `'self'`/`/_mw/` (documented integration prerequisite, not universally automatic).
3. **Streaming / WebSockets / Non-HTML:** `sub_filter` can corrupt or buffer chunked/SSE streams. We restrict `sub_filter_types text/html;` and disable `sub_filter` on streaming/WebSocket/API routes.
4. **Missing Markers:** If an HTML fragment lacks `</body>` or `</form>`, `sub_filter` leaves the response unmodified safely.

### Three-Architecture Separation (Zero Origin Code Modification)
| Target Type | Phase | Mechanism | What Middleware Can & Cannot Protect |
|---|---|---|---|
| **SSR HTML Apps** | **Phase 1** | NGINX `sub_filter` injects `<script src="/_mw/collector.js" defer></script>` before `</body>` and session-rotated hidden `<input>` traps (`aria-hidden="true"`, `tabindex="-1"`, `autocomplete="off"`) before `</form>`. | Protects page loads and form submissions with full behavioural + honeypot + HTTP cadence signals. |
| **Client-Rendered SPAs** | **Phase 2** | `sub_filter` injects `collector.js` into the SPA shell `index.html`. `collector.js` uses `MutationObserver` to attach dynamic DOM traps and wraps `fetch`/XHR to attach `X-Session-Token` and post `/telemetry`. | Protects SPA API calls from browser sessions; initial shell load relies on HTTP/session signals. |
| **Pure JSON / REST APIs** | **Phase 2** | **No HTML injection.** Relies on request cadence, HTTP header/method consistency, ephemeral token verification, and decoy API endpoints (`/_mw/api/v1/trap/*`). | **Cannot** collect mouse/scroll/keystroke telemetry when browser instrumentation is absent (e.g., direct `curl`/API clients). |

*(Note: Tarpit mitigation is **deferred** because `auth_request` cannot reliably inject per-request delays on `200 OK` without risking the `100 ms` timeout or adding `njs`/Lua modules.)*

---

## 4. Behavioural Feature Definitions (Computed In-Browser Only)

Raw `(x, y, t)`, scroll, and keydown timestamps remain strictly in browser memory and are discarded immediately after computing these **7 summary scalars**:

1. **`vel_var` (Velocity Variance):** Variance of instantaneous pointer speeds $v_i = \frac{\sqrt{(x_i - x_{i-1})^2 + (y_i - y_{i-1})^2}}{\Delta t_i}$ across consecutive samples with $\Delta t_i > 0$.
2. **`curv_ent` (Curvature Entropy):** Shannon entropy $H = -\sum_k p_k \log_2 p_k$ of discretized turning-angle differences $\Delta \theta_i = \text{atan2}(\Delta y_i, \Delta x_i) - \text{atan2}(\Delta y_{i-1}, \Delta x_{i-1})$ across 8 equal angular bins.
3. **`pause_ratio` (Pause Ratio):** Fraction of the active window duration where inter-event gap $\Delta t_i > 200\text{ ms}$.
4. **`scroll_cadence` (Scroll Cadence):** Mean rate (events/sec) of scroll/wheel events during the active window.
5. **`key_int_var` (Key Interval Variance):** Variance of inter-keystroke intervals ($\Delta t_{\text{keydown}}$) in ms within the window (no key codes or characters recorded).
6. **`evt_count` (Interaction Count):** Total count of pointer, scroll, and keydown events in the window.
7. **`dwell_ms` (Dwell Time):** Elapsed milliseconds from page/form initialization (or first focus) to telemetry flush/submission.

---

## 5. Session Bootstrap, Correlation & API Contracts

- **Unified Session Token Architecture (`_mw_sid` + Optional `X-Session-Token`):**
  1. **Canonical Browser Mechanism (`_mw_sid`):** On the first proxied request without a valid token, FastAPI `/evaluate` mints an ephemeral single-origin HMAC-SHA256 token (`base64url(sid).base64url(exp).hmac_sha256(secret, sid|exp)`, 15–30 min TTL) and returns `Set-Cookie: _mw_sid=<token>; HttpOnly; SameSite=Lax; Path=/` (with `Secure` added automatically for HTTPS deployments; session-scoped, no `Max-Age`).
  2. **Why `collector.js` Never Reads `HttpOnly` Cookies:** Both SSR `<form>` submissions and SPA/SSR `fetch('/_mw/api/v1/telemetry', {credentials: 'same-origin'})` automatically include `_mw_sid`. Thus SSR and same-origin SPA telemetry share the **exact same session** without weakening `HttpOnly`.
  3. **CSRF & Origin Protection:** All browser state-changing middleware endpoints (`POST /_mw/challenge/verify`, `POST /_mw/api/v1/session/init`, `POST /_mw/api/v1/telemetry`) validate `Origin` (falling back to `Referer`) against the configured allowed origin(s). `POST /_mw/challenge/verify` additionally validates a session-bound CSRF nonce rendered into the challenge form.
  4. **Separate Non-Browser API Authentication (`X-Session-Token`):** Pure non-browser API clients use explicit `X-Session-Token` headers (separate from browser `_mw_sid` cookie sessions) so cookie-based CSRF surfaces do not mix with API token auth.
  5. **Validation, Expiry & Rotation:** FastAPI validates the HMAC signature and `exp` before TTL-store lookup. On passing `/_mw/challenge/verify`, FastAPI **rotates** the token (mints a new `sid`/`epoch` and invalidates the prior token in the TTL store).
- **Trap-Trigger Correlation:** Both SSR hidden `<form>` fields (`_mw_hp_<nonce>`) and decoy links/API endpoints (`/_mw/api/v1/trap/<trap_id>`) correlate to the session via `_mw_sid` (or `X-Session-Token`) and the session-bound trap nonce.

### Endpoint Contracts
1. **`GET /api/v1/evaluate`** *(NGINX `auth_request` → FastAPI PDP)*
   - **Headers:** `X-Original-URI`, `X-Original-Method`, `X-Client-IP` (hashed immediately in FastAPI using daily-rotated salt; never stored), `Cookie` (`_mw_sid`) / `X-Session-Token`.
   - **Responses:** `200 OK` (Headers: `X-Decision-Tier: allow`, `Set-Cookie` if bootstrapped), `401 Unauthorized` (triggers NGINX `error_page 401` → `/_mw/challenge`), `403 Forbidden` (Block).
2. **`POST /_mw/api/v1/telemetry`** *(Edge JS → FastAPI PDP; exempt from `auth_request`)*
   - **Auth:** `_mw_sid` `HttpOnly` cookie (sent automatically via `fetch(..., {credentials: 'same-origin'})`) or `X-Session-Token` header (non-cookie fallback).
   - **Request JSON:** `{"window_ms": 5000, "summary": {"vel_var": 0.42, "curv_ent": 1.18, "pause_ratio": 0.23, "scroll_cadence": 0.8, "key_int_var": 0.15, "evt_count": 48, "dwell_ms": 3400}}`
   - **Response JSON:** `200 OK` `{"status": "recorded", "tier": "allow"}` (or `400` if malformed/raw arrays detected).
3. **`GET|POST /_mw/api/v1/trap/{trap_id}`** *(Decoy Route; exempt from `auth_request`)*
   - Flags session `trap_triggered=true` in TTL store and returns `200 OK` `{"status": "ok"}` (silent decoy).
4. **`GET /_mw/challenge` & `POST /_mw/challenge/verify`** *(Accessible Step-Up; exempt from `auth_request`)*
   - Serves keyboard/screen-reader-accessible micro-challenge; on pass, resets risk score, rotates `_mw_sid` token, and redirects/returns `200 OK`.
5. **`GET /_mw/api/v1/metrics`** *(Read-Only Aggregate Metrics)*
   - Returns `{"requests_total": int, "allow_count": int, "verify_count": int, "block_count": int, "trap_hits": int, "pdp_p95_ms": float}` (zero PII).
