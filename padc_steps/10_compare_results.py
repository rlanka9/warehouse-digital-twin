from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import json
from pathlib import Path

from padc_steps.common import write_json


def pct(before: float, after: float) -> float:
    return round(100 * (before - after) / before, 2) if before else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description="Step 10: Compare baseline and scenario KPIs.")
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    scenario = json.loads(Path(args.scenario).read_text(encoding="utf-8"))
    result = {
        "baseline": baseline,
        "scenario": scenario,
        "improvement": {
            "distance_reduction_pct": pct(
                baseline.get("total_distance_ft", 0),
                scenario.get("total_distance_ft", 0),
            ),
            "travel_time_reduction_pct": pct(
                baseline.get("total_travel_seconds", 0),
                scenario.get("total_travel_seconds", 0),
            ),
            "work_time_reduction_pct": pct(
                baseline.get("total_work_seconds", 0),
                scenario.get("total_work_seconds", 0),
            ),
            "picks_per_labor_hour_change_pct": round(
                100 * (
                    scenario.get("picks_per_labor_hour", 0)
                    - baseline.get("picks_per_labor_hour", 0)
                ) / baseline.get("picks_per_labor_hour", 1),
                2,
            ) if baseline.get("picks_per_labor_hour", 0) else 0,
        },
    }
    write_json(result, args.output)
    print(json.dumps(result["improvement"], indent=2))


if __name__ == "__main__":
    main()
