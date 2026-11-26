from __future__ import annotations

from pathlib import Path
import argparse
import json
import sys
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from padc_app.spatial.bin_parser_v2 import parse_warehouse_bin

def main():
    parser = argparse.ArgumentParser(
        description="Stage 29: Parse PA2 bins into Zone/Aisle/Side/Column/Row."
    )
    parser.add_argument("--input", required=True)
    parser.add_argument("--bin-column", default="LGPLA")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    frame = pd.read_csv(args.input, dtype=str, keep_default_na=False)

    candidates = [
        args.bin_column,
        "LGPLA",
        "STORAGE_BIN",
        "storage_bin",
        "Storage Bin",
    ]
    bin_col = next((c for c in candidates if c in frame.columns), None)
    if not bin_col:
        raise KeyError(
            "Could not find storage-bin column. "
            f"Available fields: {list(frame.columns)}"
        )

    records = []
    for value in frame[bin_col]:
        parsed = parse_warehouse_bin(value)
        if parsed:
            records.append(parsed.to_dict())
        else:
            records.append({
                "raw_bin": str(value),
                "zone": "",
                "aisle": None,
                "aisle_code": "",
                "aisle_pair": None,
                "side": "",
                "column": None,
                "column_code": "",
                "row": None,
                "row_code": "",
                "suffix": "",
                "parse_status": "UNPARSED",
            })

    parsed_df = pd.DataFrame(records)
    output_df = pd.concat(
        [frame.reset_index(drop=True), parsed_df.reset_index(drop=True)],
        axis=1,
    )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output_df.to_csv(output, index=False)

    parsed_count = int((parsed_df["parse_status"] == "PARSED").sum())

    summary = {
        "rows": len(output_df),
        "parsed": parsed_count,
        "unparsed": len(output_df) - parsed_count,
        "parse_pct": round(100 * parsed_count / len(output_df), 2) if len(output_df) else 0,
        "zones": parsed_df[parsed_df["parse_status"] == "PARSED"]["zone"].value_counts().to_dict(),
        "sides": parsed_df[parsed_df["parse_status"] == "PARSED"]["side"].value_counts().to_dict(),
        "definition": {
            "example": "W020312",
            "zone": "W",
            "aisle": "02",
            "side": "LEFT",
            "column": "03",
            "row": "12",
            "parity_rule": "EVEN aisle = LEFT; ODD aisle = RIGHT",
            "aisle_pair_rule": "01/02 corridor 1, 03/04 corridor 2, etc."
        },
        "output": str(output),
    }

    summary_path = output.parent / (output.stem + "_summary.json")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
