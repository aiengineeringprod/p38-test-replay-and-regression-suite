import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .contracts import Principal

DEFAULT_FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


@dataclass(frozen=True)
class Settings:
    """Runtime configuration. Secrets come from the environment, never from source."""

    database_url: str
    auth_keys: dict[str, Principal] = field(default_factory=dict)
    fixtures_dir: Path = DEFAULT_FIXTURES
    stale_after_seconds: float = 300.0
    max_concurrent_checks: int = 4

    @classmethod
    def from_env(cls) -> "Settings":
        keys = json.loads(os.environ["AUTH_KEYS"])
        if not isinstance(keys, dict) or not keys:
            raise ValueError("AUTH_KEYS must be a non-empty object")
        if any(len(key) < 32 or key.startswith("replace-") for key in keys):
            raise ValueError("Every API key must be random and at least 32 characters")
        return cls(
            database_url=os.environ["DATABASE_URL"],
            auth_keys={key: Principal.model_validate(value) for key, value in keys.items()},
            fixtures_dir=Path(os.getenv("P38_FIXTURES_DIR", str(DEFAULT_FIXTURES))),
            max_concurrent_checks=int(os.getenv("MAX_CONCURRENT_CHECKS", "4")),
        )
