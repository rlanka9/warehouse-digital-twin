from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from dateutil.relativedelta import relativedelta
from dotenv import load_dotenv


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must use YYYY-MM-DD") from exc


def resolve_dates(date_from: date | None, date_to: date, months: int) -> tuple[date, date]:
    if months < 1:
        raise ValueError("months must be at least 1")
    start = date_from or (date_to - relativedelta(months=months))
    if start > date_to:
        raise ValueError("date-from cannot be after date-to")
    return start, date_to


def load_environment(env_file: str) -> None:
    load_dotenv(env_file)


def workspace_path(root: str | Path, warehouse: str, date_from: date, date_to: date) -> Path:
    return (
        Path(root)
        / warehouse.strip().upper()
        / f"{date_from:%Y%m%d}_{date_to:%Y%m%d}"
    )


def write_json(data: dict, path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return output


def find_single(directory: str | Path, pattern: str) -> Path:
    matches = sorted(Path(directory).glob(pattern))
    if not matches:
        raise FileNotFoundError(f"No file matching {pattern!r} under {directory}")
    if len(matches) > 1:
        raise RuntimeError(
            f"Multiple files match {pattern!r} under {directory}: "
            + ", ".join(str(item) for item in matches)
        )
    return matches[0]
