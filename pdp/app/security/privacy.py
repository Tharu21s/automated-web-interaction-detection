"""Trusted proxy IP resolution and daily-salted client hashing."""

import hashlib
import hmac
import ipaddress
from collections.abc import Sequence
from datetime import date, timezone, datetime


def _is_trusted_proxy(peer_ip: str, trusted_cidrs: Sequence[str]) -> bool:
    try:
        addr = ipaddress.ip_address(peer_ip.strip())
    except ValueError:
        return False
    for cidr in trusted_cidrs:
        try:
            if addr in ipaddress.ip_network(cidr, strict=False):
                return True
        except ValueError:
            continue
    return False


def resolve_client_ip(
    peer_ip: str | None,
    x_client_ip: str | None,
    trusted_cidrs: Sequence[str],
) -> str:
    """Resolve the client IP enforcing the trusted-proxy boundary.

    Only accepts ``X-Client-IP`` when the direct TCP peer is within ``trusted_cidrs``
    and the header contains a single valid IP address. Otherwise ignores the header
    and returns the direct peer IP (preventing client-side header spoofing).
    """
    safe_peer = "0.0.0.0"
    if peer_ip:
        try:
            safe_peer = str(ipaddress.ip_address(peer_ip.strip()))
        except ValueError:
            safe_peer = "0.0.0.0"

    if not peer_ip or not _is_trusted_proxy(safe_peer, trusted_cidrs):
        return safe_peer

    if not x_client_ip or "," in x_client_ip:
        return safe_peer

    try:
        return str(ipaddress.ip_address(x_client_ip.strip()))
    except ValueError:
        return safe_peer


def compute_client_hash(
    client_ip: str,
    hmac_secret: str,
    day_utc: date | None = None,
) -> str:
    """Compute a daily-rotated salted HMAC-SHA256 prefix for rate-limiting only."""
    target_day = day_utc or datetime.now(timezone.utc).date()
    secret_bytes = hmac_secret.encode("utf-8")
    daily_salt = hmac.new(
        secret_bytes,
        f"daily-salt:{target_day.isoformat()}".encode("utf-8"),
        hashlib.sha256,
    ).digest()
    digest = hmac.new(daily_salt, client_ip.encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:16]
