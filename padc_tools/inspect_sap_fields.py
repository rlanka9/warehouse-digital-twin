from __future__ import annotations

import argparse
import json
from dotenv import load_dotenv

from padc_app.sap.rfc_reader import RfcTableReader, SapConnectionConfig
from padc_app.sap.wm_extractor import (
    LTAK_FIELDS, LTAP_FIELDS, LAGP_FIELDS, LQUA_FIELDS
)


REQUESTED = {
    "LTAK": LTAK_FIELDS,
    "LTAP": LTAP_FIELDS,
    "LAGP": LAGP_FIELDS,
    "LQUA": LQUA_FIELDS,
    "T301": ["LGNUM", "LGTYP", "LTYPT"],
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect live SAP table fields and compare them to the extractor."
    )
    parser.add_argument(
        "--tables",
        nargs="+",
        default=["LTAK", "LTAP", "LAGP", "LQUA", "T301"],
    )
    parser.add_argument("--env-file", default=".env")
    args = parser.parse_args()

    load_dotenv(args.env_file)
    config = SapConnectionConfig.from_env()

    report = {}
    with RfcTableReader(config) as reader:
        for table in [value.upper() for value in args.tables]:
            available = reader.get_table_fields(table)
            requested = REQUESTED.get(table, [])
            report[table] = {
                "available_field_count": len(available),
                "requested_fields": requested,
                "valid_requested_fields": [
                    field for field in requested if field in available
                ],
                "missing_requested_fields": [
                    field for field in requested if field not in available
                ],
                "available_fields": available,
            }

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
