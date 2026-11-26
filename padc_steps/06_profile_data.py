from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import json

from padc_app.adapters.lagp import load_lagp
from padc_app.adapters.lqua import load_lqua
from padc_app.adapters.ltap import load_ltap
from padc_app.analytics.profile import profile_data
from padc_steps.common import write_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Step 6: Validate/profile staged SAP extracts.")
    parser.add_argument("--ltap", required=True)
    parser.add_argument("--lagp", required=True)
    parser.add_argument("--lqua", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    result = profile_data(
        load_ltap(args.ltap),
        load_lagp(args.lagp),
        load_lqua(args.lqua),
    )
    write_json(result, args.output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
