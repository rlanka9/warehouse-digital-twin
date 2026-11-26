from __future__ import annotations

import argparse
import logging
import json
from datetime import date
from pathlib import Path

from dateutil.relativedelta import relativedelta
from dotenv import load_dotenv

from padc_app.sap.wm_client import SAPWMExtractor


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must be YYYY-MM-DD") from exc


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Extract configurable SAP WM data through /SAPDS/RFC_READ_TABLE2."
    )
    parser.add_argument("--warehouse", "--dc", dest="warehouse", default="PA2")
    parser.add_argument("--date-from", type=parse_date)
    parser.add_argument("--date-to", type=parse_date, default=date.today())
    parser.add_argument(
        "--months",
        type=int,
        default=3,
        help="Calendar-month lookback when --date-from is omitted.",
    )
    parser.add_argument("--output-dir", default="data/Raw")
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--ltap-key-batch-size", type=int, default=20)
    parser.add_argument("--env-file", default=".env")
    args = parser.parse_args()

    if args.months < 1:
        parser.error("--months must be at least 1")

    load_dotenv(args.env_file)
    date_from = args.date_from or (args.date_to - relativedelta(months=args.months))

    extractor = SAPWMExtractor.from_env(
        page_size=args.page_size,
        ltap_key_batch_size=args.ltap_key_batch_size,
    )
    dataset = extractor.extract_dataset(
        warehouse_number=args.warehouse,
        date_from=date_from,
        date_to=args.date_to,
    )
    paths = dataset.write_csv(Path(args.output_dir))

    result = {
        "warehouse_number": dataset.warehouse_number,
        "date_from": dataset.date_from.isoformat(),
        "date_to": dataset.date_to.isoformat(),
        "transfer_orders": dataset.transfer_order_count,
        "ltap_items": len(dataset.ltap),
        "lagp_bins": len(dataset.lagp),
        "lqua_quants": len(dataset.lqua),
        **{f"{name.lower()}_path": str(path) for name, path in paths.items()},
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
