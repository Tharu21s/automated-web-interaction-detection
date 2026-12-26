"""Seven bounded scalar behavioural features (privacy-preserving edge summaries).

Raw mouse coordinates (x, y, t), scroll events, keystroke timestamps, and typed
characters are never accepted by this schema. Missing features are rejected
explicitly rather than silently replaced with zero.
"""

import math
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator


class CoarseTelemetrySummary(BaseModel):
    """Exact 7-feature coarse summary computed in-browser and sent to /telemetry."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    vel_var: Annotated[float, Field(ge=0.0, le=100.0)] = ...
    curv_ent: Annotated[float, Field(ge=0.0, le=3.0)] = ...
    pause_ratio: Annotated[float, Field(ge=0.0, le=1.0)] = ...
    scroll_cadence: Annotated[float, Field(ge=0.0, le=200.0)] = ...
    key_int_var: Annotated[float, Field(ge=0.0, le=10_000_000.0)] = ...
    evt_count: StrictInt = Field(ge=0, le=10_000)
    dwell_ms: StrictInt = Field(ge=0, le=3_600_000)

    @field_validator("vel_var", "curv_ent", "pause_ratio", "scroll_cadence", "key_int_var")
    @classmethod
    def reject_non_finite(cls, value: float) -> float:
        if isinstance(value, bool) or not math.isfinite(value):
            raise ValueError("Feature must be a finite numeric scalar")
        return float(value)
