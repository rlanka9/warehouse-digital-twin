from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import json
from pathlib import Path

from padc_app.adapters.lagp import load_lagp
from padc_app.adapters.ltap import load_ltap
from padc_app.optimization.slotting import move_overrides
from padc_app.replay.engine import ReplayEngine
from padc_app.settings import load_config
from padc_app.optimization.slotting import SlottingMove
from padc_steps.common import write_json


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Step 9: Replay an approved or manually edited slotting move file."
    )
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--lagp", required=True)
    parser.add_argument("--moves", required=True)
    parser.add_argument("--config", default="config/padc.yaml")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    payload = json.loads(Path(args.moves).read_text(encoding="utf-8"))
    raw_moves = payload.get("moves", payload if isinstance(payload, list) else [])
    moves = [SlottingMove(**item) for item in raw_moves]

    engine = ReplayEngine(load_lagp(args.lagp), load_config(args.config))
    result = engine.replay(load_ltap(args.ltap), move_overrides(moves)).to_dict()
    write_json(result, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
