from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean

PICK_SOURCE_TYPES = {"200", "210", "400", "410", "500", "510", "520", "915"}
OUTBOUND_MOVEMENTS = {"601"}

DATE_TIME_CANDIDATES = [
    ("LTAK", "BDATU", "BZEIT"),
    ("LTAP", "BDATU", "BZEIT"),
    ("LTAK", "ADATU", "AZEIT"),
    ("LTAP", "ADATU", "AZEIT"),
    ("LTAK", "ERDAT", "ERZET"),
    ("LTAP", "ERDAT", "ERZET"),
    ("LTAK", "QDATU", "QZEIT"),
    ("LTAP", "QDATU", "QZEIT"),
]


def _norm(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _sap_date(value):
    v = _norm(value)
    if not v or v in {"0", "00000000"}:
        return None
    if len(v) >= 8 and v[:8].isdigit():
        try:
            return datetime.strptime(v[:8], "%Y%m%d").date()
        except ValueError:
            return None
    return None


def _sap_time(value):
    v = _norm(value)
    if not v:
        return None
    if v in {"0", "000000"}:
        return (0, 0, 0)
    digits = "".join(ch for ch in v if ch.isdigit())
    if not digits:
        return None
    digits = digits[:6].ljust(6, "0")
    try:
        hh, mm, ss = int(digits[:2]), int(digits[2:4]), int(digits[4:6])
        if hh > 23 or mm > 59 or ss > 59:
            return None
        return (hh, mm, ss)
    except ValueError:
        return None


def _candidate_timestamp(ltak, ltap, side, dfield, tfield):
    row = ltak if side == "LTAK" else ltap
    d = _sap_date(row.get(dfield))
    if d is None:
        return None, None

    t = _sap_time(row.get(tfield))
    if t is None:
        # A real SAP date with no usable time is still meaningful, but mark it clearly.
        dt = datetime(d.year, d.month, d.day)
        return dt, f"{side}:{dfield}/DATE_ONLY"

    hh, mm, ss = t
    dt = datetime(d.year, d.month, d.day, hh, mm, ss)
    return dt, f"{side}:{dfield}/{tfield}"


def resolve_release_timestamp(ltak, ltap):
    for side, dfield, tfield in DATE_TIME_CANDIDATES:
        dt, source = _candidate_timestamp(ltak, ltap, side, dfield, tfield)
        if dt is not None:
            return dt, source
    return None, "MISSING"


def read_csv(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def percentile_nearest_rank(values, pct):
    if not values:
        return 0
    vals = sorted(values)
    rank = max(1, int((pct / 100.0) * len(vals) + 0.999999))
    return vals[min(rank - 1, len(vals) - 1)]


def main():
    ap = argparse.ArgumentParser(
        description="Analyze PA2 DES release timestamps and identify timestamp clustering."
    )
    ap.add_argument(
        "--root",
        default=r"work\PA2\20260101_20260801",
        help="PA2 historical root folder.",
    )
    ap.add_argument("--ltak", default=None, help="Optional explicit LTAK.csv path.")
    ap.add_argument("--ltap", default=None, help="Optional explicit LTAP.csv path.")
    ap.add_argument(
        "--output",
        default=None,
        help="Output folder. Default: <root>/results/des_timestamp_diagnostic",
    )
    ap.add_argument(
        "--movement-types",
        nargs="*",
        default=["601"],
        help="WM movement types to include. Default: 601",
    )
    ap.add_argument(
        "--source-types",
        nargs="*",
        default=sorted(PICK_SOURCE_TYPES),
        help="Source storage types to include.",
    )
    args = ap.parse_args()

    root = Path(args.root)
    ltak_path = Path(args.ltak) if args.ltak else root / "raw" / "LTAK.csv"
    ltap_path = Path(args.ltap) if args.ltap else root / "raw" / "LTAP.csv"
    output = Path(args.output) if args.output else root / "results" / "des_timestamp_diagnostic"
    output.mkdir(parents=True, exist_ok=True)

    if not ltak_path.exists():
        raise FileNotFoundError(f"LTAK not found: {ltak_path}")
    if not ltap_path.exists():
        raise FileNotFoundError(f"LTAP not found: {ltap_path}")

    ltak_rows = read_csv(ltak_path)
    ltap_rows = read_csv(ltap_path)

    ltak_by_key = {}
    for r in ltak_rows:
        key = (_norm(r.get("LGNUM")), _norm(r.get("TANUM")))
        ltak_by_key[key] = r

    movement_types = {str(x).strip() for x in args.movement_types}
    source_types = {str(x).strip() for x in args.source_types}

    line_records = []
    filtered_lines = 0
    joined_lines = 0

    for ltap in ltap_rows:
        key = (_norm(ltap.get("LGNUM")), _norm(ltap.get("TANUM")))
        ltak = ltak_by_key.get(key, {})
        if ltak:
            joined_lines += 1

        movement = _norm(ltap.get("BWLVS")) or _norm(ltak.get("BWLVS"))
        source_type = _norm(ltap.get("VLTYP"))

        if movement not in movement_types:
            continue
        if source_type not in source_types:
            continue

        filtered_lines += 1
        ts, source = resolve_release_timestamp(ltak, ltap)

        line_records.append({
            "LGNUM": key[0],
            "TANUM": key[1],
            "TAPOS": _norm(ltap.get("TAPOS")),
            "BWLVS": movement,
            "VLTYP": source_type,
            "VLPLA": _norm(ltap.get("VLPLA")),
            "timestamp": ts,
            "timestamp_source": source,
        })

    # Roll up to TO level.
    by_to = defaultdict(list)
    for r in line_records:
        by_to[(r["LGNUM"], r["TANUM"])].append(r)

    order_rows = []
    for (lgnum, tanum), rows in by_to.items():
        valid = [r for r in rows if r["timestamp"] is not None]
        if valid:
            # DES order release = earliest valid timestamp across lines.
            earliest = min(valid, key=lambda x: x["timestamp"])
            release_ts = earliest["timestamp"]
            release_source = earliest["timestamp_source"]
        else:
            release_ts = None
            release_source = "MISSING"

        sources = Counter(r["timestamp_source"] for r in rows)
        order_rows.append({
            "LGNUM": lgnum,
            "TANUM": tanum,
            "pick_lines": len(rows),
            "release_timestamp": release_ts,
            "release_source": release_source,
            "line_timestamp_sources": dict(sources),
        })

    valid_orders = [r for r in order_rows if r["release_timestamp"] is not None]
    missing_orders = [r for r in order_rows if r["release_timestamp"] is None]

    by_day = Counter()
    by_hour = Counter()
    by_minute = Counter()
    source_orders = Counter()
    source_lines = Counter(r["timestamp_source"] for r in line_records)

    for r in valid_orders:
        ts = r["release_timestamp"]
        by_day[ts.strftime("%Y-%m-%d")] += 1
        by_hour[ts.strftime("%Y-%m-%d %H:00")] += 1
        by_minute[ts.strftime("%Y-%m-%d %H:%M")] += 1
        source_orders[r["release_source"]] += 1

    minute_counts = list(by_minute.values())
    day_counts = list(by_day.values())

    min_ts = min((r["release_timestamp"] for r in valid_orders), default=None)
    max_ts = max((r["release_timestamp"] for r in valid_orders), default=None)
    release_span_days = (
        round((max_ts - min_ts).total_seconds() / 86400.0, 3)
        if min_ts and max_ts else 0.0
    )

    summary = {
        "input": {
            "ltak_path": str(ltak_path),
            "ltap_path": str(ltap_path),
            "ltak_rows": len(ltak_rows),
            "ltap_rows": len(ltap_rows),
            "joined_ltap_rows": joined_lines,
            "filtered_outbound_pick_lines": filtered_lines,
            "movement_types": sorted(movement_types),
            "source_types": sorted(source_types),
        },
        "orders": {
            "total_orders": len(order_rows),
            "orders_with_timestamp": len(valid_orders),
            "orders_missing_timestamp": len(missing_orders),
            "timestamp_source_orders": dict(source_orders),
            "timestamp_source_lines": dict(source_lines),
        },
        "release_span": {
            "first_release": min_ts.isoformat(sep=" ") if min_ts else None,
            "last_release": max_ts.isoformat(sep=" ") if max_ts else None,
            "release_span_days": release_span_days,
            "active_days": len(by_day),
        },
        "clustering": {
            "avg_orders_per_active_day": round(mean(day_counts), 3) if day_counts else 0,
            "max_orders_per_active_day": max(day_counts) if day_counts else 0,
            "avg_orders_per_active_minute": round(mean(minute_counts), 3) if minute_counts else 0,
            "max_orders_same_minute": max(minute_counts) if minute_counts else 0,
            "p95_orders_same_minute": percentile_nearest_rank(minute_counts, 95),
            "p99_orders_same_minute": percentile_nearest_rank(minute_counts, 99),
            "minutes_with_multiple_releases": sum(1 for x in minute_counts if x > 1),
            "minutes_with_10plus_releases": sum(1 for x in minute_counts if x >= 10),
            "minutes_with_50plus_releases": sum(1 for x in minute_counts if x >= 50),
            "minutes_with_100plus_releases": sum(1 for x in minute_counts if x >= 100),
        },
    }

    # CSV outputs
    with (output / "orders_by_day.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["day", "orders"])
        for k, v in sorted(by_day.items()):
            w.writerow([k, v])

    with (output / "orders_by_hour.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["hour", "orders"])
        for k, v in sorted(by_hour.items()):
            w.writerow([k, v])

    with (output / "orders_by_minute.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["minute", "orders"])
        for k, v in sorted(by_minute.items()):
            w.writerow([k, v])

    with (output / "top_release_clusters.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["minute", "orders"])
        for k, v in sorted(by_minute.items(), key=lambda kv: (-kv[1], kv[0]))[:100]:
            w.writerow([k, v])

    with (output / "order_release_timestamps.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["LGNUM", "TANUM", "pick_lines", "release_timestamp", "release_source"])
        for r in sorted(
            order_rows,
            key=lambda x: (
                x["release_timestamp"] is None,
                x["release_timestamp"] or datetime.max,
                x["TANUM"],
            ),
        ):
            w.writerow([
                r["LGNUM"],
                r["TANUM"],
                r["pick_lines"],
                r["release_timestamp"].isoformat(sep=" ") if r["release_timestamp"] else "",
                r["release_source"],
            ])

    with (output / "timestamp_diagnostic_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(json.dumps(summary, indent=2))
    print()
    print(f"Diagnostic files written to: {output}")
    print(f"  - timestamp_diagnostic_summary.json")
    print(f"  - order_release_timestamps.csv")
    print(f"  - orders_by_day.csv")
    print(f"  - orders_by_hour.csv")
    print(f"  - orders_by_minute.csv")
    print(f"  - top_release_clusters.csv")


if __name__ == "__main__":
    main()
