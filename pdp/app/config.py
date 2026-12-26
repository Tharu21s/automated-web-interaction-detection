"""Environment-driven configuration for the FastAPI Policy Decision Point (PDP)."""

import ipaddress

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_SECRETS = frozenset({
    "dev-ephemeral-secret-change-in-production",
    "changeme",
    "secret",
    "password",
    "default",
    "test-secret",
})


class PDPSettings(BaseSettings):
    """Configuration settings for PDP security, privacy, and bounded execution."""

    model_config = SettingsConfigDict(env_prefix="PDP_", case_sensitive=False)

    hmac_secret: SecretStr = Field(
        ...,
        description="Required >=32-char secret for HMAC session tokens and daily IP salt.",
    )
    session_ttl_seconds: int = Field(default=1800, ge=60, le=3600)
    session_max_size: int = Field(default=10000, ge=100)

    evaluate_deadline_ms: int = Field(default=80, ge=10, le=500)
    max_concurrent_evaluations: int = Field(default=64, ge=1, le=1024)

    cookie_name: str = "_mw_sid"
    cookie_secure: bool = False
    api_token_header: str = "X-Session-Token"

    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:8080", "http://localhost:8080"]
    )
    trusted_proxy_cidrs: list[str] = Field(
        default_factory=lambda: ["127.0.0.1/32", "::1/128"],
        description="Narrowly scoped trusted proxy CIDRs (override in Docker Compose).",
    )

    challenge_rate_window_seconds: int = Field(default=60, ge=1, le=3600)
    challenge_session_get_limit: int = Field(default=10, ge=1, le=1000)
    challenge_session_fail_limit: int = Field(default=5, ge=1, le=1000)
    challenge_global_new_session_limit: int = Field(default=120, ge=1, le=100000)
    challenge_global_dispatch_limit: int = Field(default=300, ge=1, le=100000)

    metrics_token: SecretStr | None = Field(
        default=None,
        description="Internal token for /_mw/api/v1/metrics (required when metrics_auth_required=True).",
    )
    metrics_auth_required: bool = Field(
        default=False,
        description="Fail closed on startup/access if metrics_token is missing or weak (enabled in Docker).",
    )
    metrics_db_path: str | None = Field(
        default=None,
        description="Optional SQLite DB path for persistent aggregate metrics (disabled by default).",
    )

    @field_validator("hmac_secret")
    @classmethod
    def validate_hmac_secret(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value().strip()
        if len(raw) < 32:
            raise ValueError("PDP_HMAC_SECRET must be at least 32 characters")
        if raw.lower() in _WEAK_SECRETS:
            raise ValueError("PDP_HMAC_SECRET must not be a default or placeholder value")
        if len(set(raw)) < 8:
            raise ValueError("PDP_HMAC_SECRET has insufficient character diversity")
        return value

    @field_validator("trusted_proxy_cidrs")
    @classmethod
    def validate_trusted_proxy_cidrs(cls, cidrs: list[str]) -> list[str]:
        for cidr in cidrs:
            net = ipaddress.ip_network(cidr, strict=False)
            if net.prefixlen == 0:
                raise ValueError(f"Overly broad wildcard CIDR not allowed: {cidr}")
        return cidrs

    @model_validator(mode="after")
    def validate_metrics_auth(self) -> "PDPSettings":
        if self.metrics_auth_required:
            if self.metrics_token is None:
                raise ValueError("PDP_METRICS_TOKEN is required when PDP_METRICS_AUTH_REQUIRED=true")
            raw = self.metrics_token.get_secret_value().strip()
            if len(raw) < 32 or raw.lower() in _WEAK_SECRETS or len(set(raw)) < 8:
                raise ValueError("PDP_METRICS_TOKEN must be >= 32 diverse non-default characters")
        return self
