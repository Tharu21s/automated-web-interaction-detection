"""Pure-Python stdlib PDF 1.4 and TXT security-event report generators (zero external deps)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

_PRIVACY_NOTE = (
    "Privacy Notice: Aggregate operational events only. Contains zero session IDs, "
    "cookies, CSRF tokens, raw IP addresses, raw User-Agents, or raw behavioural telemetry."
)


def _pdf_escape(text: str) -> str:
    safe = "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in text)
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _format_event_line(ev: dict[str, Any]) -> str:
    eid = ev.get("event_id", "-")
    ts = ev.get("ts_utc", "--")
    etype = ev.get("event_type", "--")
    dec = ev.get("decision", "--")
    method = ev.get("method", "--")
    reasons = ",".join(ev.get("reason_codes") or []) or "--"
    extra = ""
    if ev.get("risk_score") is not None:
        extra += f" score={ev['risk_score']}"
    if ev.get("pdp_status") is not None:
        extra += f" pdp={ev['pdp_status']}"
    return f"#{eid} | {ts} | {method:<4} | {dec:<10} | {etype} | {reasons}{extra}"


def build_txt_report(events: list[dict[str, Any]], generated_utc: str | None = None) -> bytes:
    """Render retained security events into a structured UTF-8 TXT report."""
    ts_now = generated_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines = [
        "Privacy-Aware Adaptive Passive CAPTCHA Middleware — Security Events Report",
        f"Generated (UTC): {ts_now}",
        f"Total Exported Events: {len(events)}",
        _PRIVACY_NOTE,
        "=" * 96,
        "ID | UTC Timestamp        | Meth | Decision   | Event Type          | Reason Codes",
        "-" * 96,
    ]
    if not events:
        lines.append("(No security events retained in current window.)")
    else:
        for ev in reversed(events):
            lines.append(_format_event_line(ev))
    lines.append("=" * 96)
    return ("\n".join(lines) + "\n").encode("utf-8")


def build_pdf_report(events: list[dict[str, Any]], generated_utc: str | None = None) -> bytes:
    """Render retained security events into a valid multi-page PDF 1.4 document."""
    ts_now = generated_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ordered = list(reversed(events))

    # Build wrapped text lines for body
    body_lines: list[str] = []
    if not ordered:
        body_lines.append("No security events retained in current window.")
    else:
        for ev in ordered:
            raw = _format_event_line(ev)
            while len(raw) > 95:
                body_lines.append(raw[:95])
                raw = "    " + raw[95:]
            body_lines.append(raw)

    lines_per_page = 42
    pages_lines: list[list[str]] = [
        body_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(body_lines)), lines_per_page)
    ]
    total_pages = len(pages_lines)

    # PDF objects: 1=Catalog, 2=Pages, 3=FontRegular, 4=FontBold, then (Page, Content) pairs
    objects: list[bytes] = []
    page_obj_nums: list[int] = []

    # Placeholder slots for 1..4
    objects.append(b"")  # 1: Catalog
    objects.append(b"")  # 2: Pages
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")  # 3
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")  # 4

    for idx, chunk in enumerate(pages_lines, start=1):
        stream_cmds = [
            "BT",
            "/F2 13 Tf",
            "40 755 Td",
            "(Adaptive CAPTCHA - Security Events Report) Tj",
            "/F1 9 Tf",
            "0 -18 Td",
            f"(Generated UTC: {_pdf_escape(ts_now)}   |   Total Exported Events: {len(ordered)}) Tj",
            "0 -14 Td",
            f"({_pdf_escape(_PRIVACY_NOTE[:95])}) Tj",
            "0 -12 Td",
            f"({_pdf_escape(_PRIVACY_NOTE[95:])}) Tj",
            "0 -18 Td",
            "(-----------------------------------------------------------------------------------------------) Tj",
        ]
        for line in chunk:
            stream_cmds.append("0 -13 Td")
            stream_cmds.append(f"({_pdf_escape(line)}) Tj")

        stream_cmds.extend(
            [
                "ET",
                "BT",
                "/F1 9 Tf",
                "40 28 Td",
                f"(Page {idx} of {total_pages}) Tj",
                "ET",
            ]
        )
        stream_bytes = "\n".join(stream_cmds).encode("ascii")
        content_num = len(objects) + 1
        page_num = len(objects) + 2
        objects.append(f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_num} 0 R >>".encode("ascii")
        )
        page_obj_nums.append(page_num)

    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {total_pages} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj_id, obj_body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_id} 0 obj\n".encode("ascii"))
        out.extend(obj_body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)
