from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import logging
from datetime import date

from padc_app.sap.wm_client import SAPWMExtractor
from padc_steps.common import load_environment, parse_date, resolve_dates, workspace_path, write_json


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description="Step 1: Extract date-bounded LTAK headers.")
    parser.add_argument("--dc", "--warehouse", dest="warehouse", default="PA2")
    parser.add_argument("--date-from", type=parse_date)
    parser.add_argument("--date-to", type=parse_date, default=date.today())
    parser.add_argument("--months", type=int, default=3)
    parser.add_argument("--workspace-root", default="work")
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--page-size", type=int, default=5000)
    args = parser.parse_args()

    load_environment(args.env_file)
    start, end = resolve_dates(args.date_from, args.date_to, args.months)
    warehouse = args.warehouse.strip().upper()
    workspace = workspace_path(args.workspace_root, warehouse, start, end)
    raw = workspace / "raw"
    raw.mkdir(parents=True, exist_ok=True)

    sap = SAPWMExtractor.from_env(page_size=args.page_size)
    frame = sap.get_ltak(warehouse, start, end)
    output = raw / "LTAK.csv"
    frame.to_csv(output, index=False)

    result = {
        "step": "01_extract_ltak",
        "warehouse": warehouse,
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "rows": len(frame),
        "transfer_orders": int(frame["TANUM"].astype(str).str.strip().nunique()) if "TANUM" in frame else 0,
        "output": str(output),
    }
    write_json(result, workspace / "01_ltak_result.json")
    print(result)


if __name__ == "__main__":
    main()
