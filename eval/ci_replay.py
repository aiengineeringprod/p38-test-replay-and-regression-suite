"""CI replay gate. Exit 0 only when:
  1. every cassette replays with an identical diff and a matching digest (deterministic replay),
  2. the stable build passes every regression check against its own cassettes, and
  3. the candidate build fails exactly the scenarios that carry the seeded regression.

Run from the project root:  PYTHONPATH=backend python eval/ci_replay.py --fixtures fixtures
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from app.agent.variants import BUILDS
from app.library import load_library
from app.replay.regression import regression_check
from app.replay.replayer import replay

SEEDED_REGRESSION_SCENARIOS = {"refund-over-limit"}


async def gate(fixtures: Path) -> tuple[bool, dict]:
    library = load_library(fixtures)
    orders = library.dataset.orders
    replays, stable, candidate = [], [], []
    for cassette in library.cassettes.values():
        outcome = await replay(cassette, orders)
        replays.append(
            {
                "cassette": cassette.cassette_id,
                "passed": outcome.passed,
                "digest_match": outcome.determinism.match,
                "divergences": outcome.diff.divergence_count,
            }
        )
        for build, sink in ((BUILDS["stable"], stable), (BUILDS["candidate"], candidate)):
            result = await regression_check(cassette, build, orders)
            sink.append(
                {
                    "cassette": cassette.cassette_id,
                    "passed": result.passed,
                    "divergences": result.diff.divergence_count,
                    "first_divergence_index": result.diff.first_divergence_index,
                    "categories": result.diff.categories,
                }
            )
    failed_candidate = {item["cassette"] for item in candidate if not item["passed"]}
    checks = {
        "replay_deterministic": all(item["passed"] for item in replays),
        "stable_passes_all": all(item["passed"] for item in stable),
        "seeded_regression_detected_exactly": failed_candidate == SEEDED_REGRESSION_SCENARIOS,
    }
    report = {
        "dataset_version": library.dataset.dataset_version,
        "checks": checks,
        "replay": replays,
        "stable": stable,
        "candidate": candidate,
    }
    return all(checks.values()), report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fixtures", type=Path, default=Path(__file__).resolve().parents[1] / "fixtures"
    )
    args = parser.parse_args()
    ok, report = asyncio.run(gate(args.fixtures))
    print(json.dumps(report, indent=2))
    sys.exit(0 if ok else 1)
