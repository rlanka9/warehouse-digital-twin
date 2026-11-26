from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import logging
from pathlib import Path

from padc_app.sap.wm_client import SAPWMExtractor
from padc_steps.common import load_environment, write_json


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Step 05: Extract T301 snapshot.")
    parser.add_argument("--dc", "--warehouse", dest="warehouse", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--page-size", type=int, default=5000)
    args = parser.parse_args()

    load_environment(args.env_file)
    warehouse = args.warehouse.strip().upper()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    sap = SAPWMExtractor.from_env(page_size=args.page_size)
    frame = sap.get_t301(warehouse)
    frame.to_csv(output, index=False)

    result = {
        "step": "05_extract_t301",
        "warehouse": warehouse,
        "rows": len(frame),
        "output": str(output),
    }
    write_json(result, output.parent.parent / "05_t301_result.json")
    print(result)


if __name__ == "__main__":
    main()
