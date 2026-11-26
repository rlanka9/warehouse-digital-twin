from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import logging
from pathlib import Path

import pandas as pd

from padc_app.sap.wm_client import SAPWMExtractor
from padc_steps.common import load_environment, write_json


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(
        description="Step 2: Extract LTAP items for transfer orders listed in an LTAK checkpoint."
    )
    parser.add_argument("--dc", "--warehouse", dest="warehouse", required=True)
    parser.add_argument("--ltak", required=True, help="Path to Step 1 LTAK.csv")
    parser.add_argument("--output", help="Output LTAP.csv path; defaults beside LTAK.")
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--batch-size", type=int, default=20)
    args = parser.parse_args()

    load_environment(args.env_file)
    warehouse = args.warehouse.strip().upper()
    ltak_path = Path(args.ltak)
    ltak = pd.read_csv(ltak_path, dtype=str).fillna("")
    if "TANUM" not in ltak.columns:
        raise ValueError("LTAK checkpoint does not contain TANUM")

    to_numbers = (
        ltak["TANUM"].astype(str).str.strip().replace("", pd.NA).dropna().drop_duplicates()
    )
    output = Path(args.output) if args.output else ltak_path.with_name("LTAP.csv")

    sap = SAPWMExtractor.from_env(
        page_size=args.page_size,
        ltap_key_batch_size=args.batch_size,
    )
    frame = sap.get_ltap(warehouse, to_numbers)
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)

    result = {
        "step": "02_extract_ltap",
        "warehouse": warehouse,
        "input_ltak": str(ltak_path),
        "transfer_orders_requested": len(to_numbers),
        "rows": len(frame),
        "output": str(output),
    }
    write_json(result, output.parent.parent / "02_ltap_result.json")
    print(result)


if __name__ == "__main__":
    main()
