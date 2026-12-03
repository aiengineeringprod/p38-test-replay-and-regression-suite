"""Record the stable build over every scenario in the dataset into fixtures/cassettes.

Run from the project root:  PYTHONPATH=backend python eval/record_cassettes.py
The recorded_at timestamp is fixed so that re-recording an unchanged build gives byte-identical files.
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

from app.agent.variants import BUILDS
from app.library import load_library
from app.replay.recorder import record

RECORDED_AT = datetime.fromisoformat("2026-12-03T00:00:00+00:00")


async def main(fixtures: Path) -> None:
    library = load_library(fixtures)
    build = BUILDS["stable"]
    out = fixtures / "cassettes"
    out.mkdir(parents=True, exist_ok=True)
    for scenario in library.dataset.scenarios:
        cassette = await record(
            scenario=scenario,
            build=build,
            orders=library.dataset.orders,
            dataset_version=library.dataset.dataset_version,
            recorded_at=RECORDED_AT,
        )
        path = out / f"{scenario.id}.json"
        path.write_text(cassette.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(
            json.dumps(
                {
                    "cassette": scenario.id,
                    "status": cassette.final.status,
                    "steps": len(cassette.steps),
                }
            )
        )


if __name__ == "__main__":
    import asyncio

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fixtures", type=Path, default=Path(__file__).resolve().parents[1] / "fixtures"
    )
    asyncio.run(main(parser.parse_args().fixtures))
