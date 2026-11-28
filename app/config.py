"""Settings from environment variables (no .env file is read here)."""

import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    value = os.environ.get(name, "").strip()
    return int(value) if value else default


def _env_float(name: str, default: float) -> float:
    value = os.environ.get(name, "").strip()
    return float(value) if value else default


def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name, "").strip().lower()
    return value in ("1", "true", "yes", "on") if value else default


@dataclass(frozen=True)
class Settings:
    db_path: str = "data/ispindel.db"
    # Full Grainfather URL, e.g. http://community.grainfather.com/iot/<id>/ispindel.
    # Empty disables forwarding (readings are still logged).
    grainfather_url: str = ""
    # Initial values for the master switch and the throttle. Both can be changed at
    # runtime in the dashboard; the changed value is stored in the DB and wins.
    forward_enabled: bool = True
    # Forward at most once per this many seconds; readings in between are only logged.
    forward_min_interval: int = 900
    forward_timeout: float = 10.0
    # Initial values, changeable in the dashboard like the two above. Own tilt -> SG formula
    # (iSpindel syntax, variables tilt and temp); empty forwards the iSpindel's gravity.
    gravity_formula: str = ""
    # Unit sent to Grainfather: SG (name gets the ",SG" suffix) or P (converted to Plato).
    grainfather_unit: str = "SG"
    # Delete readings older than this many days; 0 keeps everything.
    retention_days: int = 0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            db_path=os.environ.get("DB_PATH", cls.db_path),
            grainfather_url=os.environ.get("GRAINFATHER_URL", "").strip(),
            forward_enabled=_env_bool("FORWARD_ENABLED", cls.forward_enabled),
            forward_min_interval=_env_int("FORWARD_MIN_INTERVAL", cls.forward_min_interval),
            forward_timeout=_env_float("FORWARD_TIMEOUT", cls.forward_timeout),
            gravity_formula=os.environ.get("GRAVITY_FORMULA", cls.gravity_formula).strip(),
            grainfather_unit=os.environ.get("GRAINFATHER_UNIT", "").strip().upper() or cls.grainfather_unit,
            retention_days=_env_int("RETENTION_DAYS", cls.retention_days),
        )
