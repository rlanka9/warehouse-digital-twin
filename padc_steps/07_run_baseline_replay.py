from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import json

from padc_app.adapters.lagp import load_lagp
from padc_app.adapters.ltap import load_ltap
from padc_app.replay.engine import ReplayEngine
from padc_app.settings import load_config
from padc_steps.common import write_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Step 7: Run baseline historical replay.")
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--lagp", required=True)
    parser.add_argument("--config", default="config/padc.yaml")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    events = load_ltap(args.ltap)
    bins = load_lagp(args.lagp)
    result = ReplayEngine(bins, load_config(args.config)).replay(events).to_dict()
    write_json(result, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
