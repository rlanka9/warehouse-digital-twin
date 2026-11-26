from __future__ import annotations

import argparse
import logging
import json
import tempfile
from datetime import date
from pathlib import Path

from dateutil.relativedelta import relativedelta
from dotenv import load_dotenv

from padc_app.adapters.lagp import load_lagp
from padc_app.adapters.lqua import load_lqua
from padc_app.adapters.ltap import load_ltap
from padc_app.analytics.profile import profile_data
from padc_app.optimization.slotting import move_overrides, recommend_moves
from padc_app.replay.engine import ReplayEngine
from padc_app.sap.wm_client import SAPWMExtractor
from padc_app.settings import load_config


def parse_date(value: str) -> date:
    return date.fromisoformat(value)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Extract SAP WM data and immediately run replay/slotting."
    )
    parser.add_argument("--warehouse", "--dc", dest="warehouse", default="PA2")
    parser.add_argument("--date-from", type=parse_date)
    parser.add_argument("--date-to", type=parse_date, default=date.today())
    parser.add_argument("--months", type=int, default=3)
    parser.add_argument("--max-moves", type=int, default=25)
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--ltap-key-batch-size", type=int, default=20)
    parser.add_argument("--config", default="config/padc.yaml")
    parser.add_argument("--env-file", default=".env")
    parser.add_argument("--output", default="output")
    parser.add_argument(
        "--keep-extracts",
        action="store_true",
        help="Keep extracted CSVs under output/extracts.",
    )
    args = parser.parse_args()

    if args.months < 1:
        parser.error("--months must be at least 1")
    if args.max_moves < 0:
        parser.error("--max-moves cannot be negative")

    load_dotenv(args.env_file)
    date_from = args.date_from or (args.date_to - relativedelta(months=args.months))
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    extractor = SAPWMExtractor.from_env(
        page_size=args.page_size,
        ltap_key_batch_size=args.ltap_key_batch_size,
    )
    dataset = extractor.extract_dataset(args.warehouse, date_from, args.date_to)

    if args.keep_extracts:
        extract_dir = output_dir / "extracts"
        paths = dataset.write_csv(extract_dir)
    else:
        temp = tempfile.TemporaryDirectory()
        paths = dataset.write_csv(Path(temp.name))

    cfg = load_config(args.config)
    events = load_ltap(paths["LTAP"])
    bins = load_lagp(paths["LAGP"])
    quants = load_lqua(paths["LQUA"])

    engine = ReplayEngine(bins, cfg)
    baseline = engine.replay(events)
    moves = recommend_moves(events, bins, cfg, max_moves=args.max_moves)
    scenario = engine.replay(events, move_overrides(moves))

    result = {
        "selection": {
            "warehouse_number": dataset.warehouse_number,
            "date_from": dataset.date_from.isoformat(),
            "date_to": dataset.date_to.isoformat(),
            "transfer_orders": dataset.transfer_order_count,
        },
        "profile": profile_data(events, bins, quants),
        "baseline": baseline.to_dict(),
        "scenario": scenario.to_dict(),
        "moves": [move.to_dict() for move in moves],
        "improvement": {
            "distance_reduction_pct": round(
                100 * (baseline.total_distance_ft - scenario.total_distance_ft)
                / baseline.total_distance_ft,
                2,
            ) if baseline.total_distance_ft else 0,
            "work_time_reduction_pct": round(
                100 * (baseline.total_work_seconds - scenario.total_work_seconds)
                / baseline.total_work_seconds,
                2,
            ) if baseline.total_work_seconds else 0,
        },
    }

    result_path = output_dir / "sap_replay_result.json"
    result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["improvement"], indent=2))
    print(f"Full result: {result_path}")


if __name__ == "__main__":
    main()
