from __future__ import annotations

from pathlib import Path
import argparse
import json
import pandas as pd


def read_csv(path: Path):
    return pd.read_csv(path, low_memory=False) if path.exists() else pd.DataFrame()


def main():
    p = argparse.ArgumentParser(
        description="Review Step 43C PA2 production profile outputs."
    )

    p.add_argument(
        "--profile-dir",
        default=r"work\PA2\production\profile",
    )

    a = p.parse_args()
    root = Path(a.profile_dir)

    summary_path = root / "production_profile_summary.json"

    if not summary_path.exists():
        raise SystemExit(
            f"Profile summary not found: {summary_path}"
        )

    summary = json.loads(
        summary_path.read_text(encoding="utf-8")
    )

    print("\n=== PA2 PRODUCTION PROFILE ===")
    print(
        "Sources:",
        ", ".join(summary.get("sources_loaded", [])),
    )
    print(
        "Material universe:",
        f"{summary.get('material_universe_count', 0):,}",
    )
    print(
        "Deliveries:",
        f"{summary.get('delivery_count', 0):,}",
    )
    print(
        "Read errors:",
        summary.get("read_errors", 0),
    )

    print("\n=== SOURCE ROW COUNTS ===")
    for source, rows in sorted(
        summary.get("source_rows", {}).items()
    ):
        print(f"{source:12s} {rows:>12,}")

    rel = read_csv(
        root / "relationship_quality.csv"
    )

    if not rel.empty:
        print("\n=== RELATIONSHIP QUALITY ===")
        for row in rel.itertuples():
            print(
                f"{row.match_pct:7.2f}%  "
                f"{row.relationship}"
            )

    slot = read_csv(
        root / "slotting_readiness.csv"
    )

    if not slot.empty:
        print("\n=== SLOTTING DATA GAPS ===")

        gaps = slot[
            slot["readiness"] != "READY"
        ].copy()

        if gaps.empty:
            print("No current slotting-profile gaps.")
        else:
            for row in gaps.itertuples():
                print(
                    f"{row.readiness:15s} "
                    f"{row.source}.{row.field:12s} "
                    f"{row.capability}"
                )

    shelf = read_csv(
        root / "batch_shelf_life_profile.csv"
    )

    if not shelf.empty:
        print("\n=== FIFO / FEFO READINESS ===")
        for row in shelf.itertuples():
            print(
                f"{row.source}.{row.field:8s} "
                f"{row.population_pct:7.2f}%  "
                f"{row.meaning}"
            )

    print(
        "\nDetailed outputs are under:",
        root,
    )


if __name__ == "__main__":
    main()
