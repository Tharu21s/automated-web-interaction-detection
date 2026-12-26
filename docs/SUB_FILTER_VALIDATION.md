# NGINX `sub_filter` Limitations & Supported HTML Injection Validation

This document records the technical constraints of `ngx_http_sub_module` (`sub_filter`) before implementing HTML honeypot and collector injection in later milestones.

---

## 1. Documented `sub_filter` Limitations

1. **Upstream Compression (`gzip` / `br`):**
   - `sub_filter` cannot parse compressed response bodies from the origin server and will silently skip replacements.
   - **Mitigation:** NGINX must send `proxy_set_header Accept-Encoding "";` to the origin on HTML routes (and optionally re-compress outbound responses with `gzip on;`).
2. **Content-Security-Policy (CSP):**
   - Strict origin `Content-Security-Policy` headers (e.g., `script-src 'none'` or nonce-only `script-src`) will block injected scripts.
   - **Mitigation:** Inject an external same-origin script `<script src="/_mw/collector.js" defer></script>` rather than inline `<script>` blocks, and document that target origins using strict CSP must permit `'self'` / `/_mw/`.
3. **Streaming, Chunked & WebSocket Responses:**
   - `sub_filter` can corrupt or buffer real-time streaming responses (SSE, chunked streams, WebSockets).
   - **Mitigation:** Enable `sub_filter` only on standard buffered `text/html` locations; exclude streaming, WebSocket, and `/api/*` routes.
4. **Non-HTML Content Types:**
   - **Mitigation:** Restrict `sub_filter_types text/html;` so JSON, CSS, JS, and binary assets are never scanned.
5. **Missing Injection Markers:**
   - If an HTML response or fragment lacks `</body>` or `</form>`, `sub_filter` performs no replacement and passes the response through safely.

---

## 2. Supported SSR Injection Approach (Validated Target)

- **Supported Responses:** Standard buffered `200 OK` `text/html` responses containing explicit `</form>` and `</body>` markers.
- **Collector Injection:** `sub_filter '</body>' '<script src="/_mw/collector.js" defer></script></body>';` (`sub_filter_once on;`).
- **Honeypot Injection (Future Milestone):** `sub_filter '</form>' '<div aria-hidden="true" style="position:absolute;left:-9999px;top:-9999px;"><input type="text" name="_mw_hp_field" tabindex="-1" autocomplete="off"></div></form>';` (`sub_filter_once off;` so multiple forms on a page are protected).
- **Unsupported Responses:** Pass through unmodified without breaking origin functionality.
