"""Loads the versioned scenario dataset and the recorded cassettes from the fixtures folder.

Cassette files are validated against the cassette model on load. Lookups are by allowlisted
identifier only, so a crafted ID cannot reach a path outside the cassette folder.
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .contracts import ID_PATTERN, Cassette, CassetteSummary, DomainError

_ID = re.compile(ID_PATTERN)


class ScenarioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=ID_PATTERN)
    title: str
    category: str
    tenant_id: str
    request: str
    max_steps: int
    deadline_ms: int
    max_retries: int
    tool_faults: dict[str, list[str]] = Field(default_factory=dict)
    model_script: list[str]


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_version: str
    description: str
    orders: dict[str, dict[str, Any]]
    scenarios: list[ScenarioSpec]


@dataclass
class Library:
    dataset: Dataset
    cassettes: dict[str, Cassette] = field(default_factory=dict)
    cassette_files: dict[str, str] = field(default_factory=dict)

    def scenario(self, scenario_id: str) -> ScenarioSpec:
        for scenario in self.dataset.scenarios:
            if scenario.id == scenario_id:
                return scenario
        raise DomainError(404, "SCENARIO_NOT_FOUND", "No scenario with that ID in the dataset")

    def cassette(self, cassette_id: str) -> Cassette:
        if not _ID.fullmatch(cassette_id) or cassette_id not in self.cassettes:
            raise DomainError(404, "CASSETTE_NOT_FOUND", "No cassette with that ID")
        return self.cassettes[cassette_id]

    def summaries(self) -> list[CassetteSummary]:
        return [
            CassetteSummary(
                cassette_id=cassette.cassette_id,
                cassette_version=cassette.cassette_version,
                title=cassette.scenario.title,
                category=cassette.scenario.category,
                dataset_version=cassette.dataset_version,
                recorded_variant=cassette.recorded_from.target_variant,
                step_count=len(cassette.steps),
                final_status=cassette.final.status,
                digest=cassette.final.digest,
            )
            for cassette in sorted(self.cassettes.values(), key=lambda item: item.cassette_id)
        ]


def load_library(fixtures_dir: Path) -> Library:
    dataset = Dataset.model_validate(
        json.loads((fixtures_dir / "scenarios" / "support-v1.json").read_text(encoding="utf-8"))
    )
    library = Library(dataset=dataset)
    cassette_dir = fixtures_dir / "cassettes"
    for path in sorted(cassette_dir.glob("*.json")):
        cassette = Cassette.model_validate(json.loads(path.read_text(encoding="utf-8")))
        if path.stem != cassette.cassette_id:
            raise ValueError(f"{path.name} must be named after its cassette_id")
        library.cassettes[cassette.cassette_id] = cassette
        library.cassette_files[cassette.cassette_id] = path.name
    return library
