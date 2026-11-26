from __future__ import annotations

from pathlib import Path
import argparse, json, sys
import networkx as nx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.adapters.ltap import load_ltap
from padc_app.scenario.scenario_model import load_scenario
from padc_app.scenario.scenario_runner import ScenarioExecutionError, run_scenario


def main():
    p = argparse.ArgumentParser(description="Stage 24: run a warehouse digital-twin scenario")
    p.add_argument("--scenario", required=True)
    p.add_argument("--ltap", required=True)
    p.add_argument("--graph", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()

    scenario = load_scenario(a.scenario)
    graph = nx.read_graphml(a.graph)
    events = load_ltap(a.ltap)

    try:
        result = run_scenario(
            scenario,
            graph,
            events,
            project_root=PROJECT_ROOT,
        )
    except ScenarioExecutionError as e:
        print(json.dumps({
            "status": "FAILED",
            "scenario": scenario.scenario.id,
            "error": str(e),
        }, indent=2))
        raise SystemExit(2)

    out = Path(a.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
