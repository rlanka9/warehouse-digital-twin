from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Sequence

import pandas as pd

from padc_app.sap.rfc_reader import RfcTableReader, SapConnectionConfig, write_csv


LTAK_FIELDS = [
    "LGNUM", "TANUM", "BWLVS", "BDATU", "BZEIT", "BNAME", "KQUIT",
    "QDATU", "BETYP", "BENUM", "VBELN", "STDAT", "STUZT", "ENDAT",
    "ENUZT", "ISTWM", "ZEIEI", "LGTOR", "LGBZO", "NOITM",
]

LTAP_FIELDS = [
    "LGNUM", "TANUM", "TAPOS", "MATNR", "WERKS", "CHARG", "BESTQ",
    "SOBKZ", "SONUM", "VLTYP", "VLPLA", "VLBER", "LQNUM", "VSOLM",
    "VISTM", "ALTME", "NLTYP", "NLPLA", "NLBER", "NSOLM", "NISTM",
    "QDATU", "QZEIT", "QNAME", "PQUIT", "BRGEW", "GEWEI", "LENUM",
    "NLENR",
]

LAGP_FIELDS = [
    "LGNUM", "LGTYP", "LGPLA", "LGBER", "SKZUE", "SKZUA", "KZLER",
    "ANZQU", "MAXQU", "MAXLE", "MGEWI", "GEWEI", "GEWIC", "LZONE",
    "XCORD", "YCORD", "ZCORD",
]

LQUA_FIELDS = [
    "LGNUM", "LQNUM", "MATNR", "WERKS", "CHARG", "BESTQ", "SOBKZ",
    "SONUM", "LGTYP", "LGPLA", "PLPOS", "GESME", "VERME", "EINME",
    "MEINS", "GESGW", "GEWEI", "LENUM", "LQVER",
]


@dataclass(frozen=True)
class WmExtractionRequest:
    warehouse_number: str
    date_from: date
    date_to: date
    output_dir: Path = Path("data/Raw")
    ltap_key_batch_size: int = 20
    page_size: int = 5000

    def validate(self) -> None:
        if not self.warehouse_number.strip():
            raise ValueError("warehouse_number is required")
        if self.date_from > self.date_to:
            raise ValueError("date_from cannot be after date_to")


def sap_date(value: date) -> str:
    return value.strftime("%Y%m%d")


def warehouse_filter(warehouse_number: str) -> str:
    safe = RfcTableReader.quote(warehouse_number.strip().upper())
    return f"LGNUM = '{safe}'"


def extract_wm_snapshot(
    connection_config: SapConnectionConfig,
    request: WmExtractionRequest,
) -> dict[str, Path | int | str]:
    """Extract a date-bounded WM activity set and current topology/inventory.

    LTAK is filtered by warehouse and TO creation date (BDATU). LTAP is then
    restricted to the exact TANUM values selected from LTAK. LAGP and LQUA are
    current-state snapshots for the configured warehouse.
    """
    request.validate()
    output_dir = Path(request.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    lgnum = request.warehouse_number.strip().upper()
    header_options = [
        warehouse_filter(lgnum),
        f"AND BDATU >= '{sap_date(request.date_from)}'",
        f"AND BDATU <= '{sap_date(request.date_to)}'",
    ]

    with RfcTableReader(connection_config, page_size=request.page_size) as reader:
        ltak = reader.read_table("LTAK", fields=LTAK_FIELDS, options=header_options)
        to_numbers = ltak.get("TANUM", pd.Series(dtype=str)).astype(str).str.strip().drop_duplicates()

        ltap = reader.read_by_key_batches(
            table_name="LTAP",
            fields=LTAP_FIELDS,
            base_options=[warehouse_filter(lgnum)],
            key_field="TANUM",
            key_values=to_numbers,
            batch_size=request.ltap_key_batch_size,
        )
        lagp = reader.read_table(
            "LAGP", fields=LAGP_FIELDS, options=[warehouse_filter(lgnum)]
        )
        lqua = reader.read_table(
            "LQUA", fields=LQUA_FIELDS, options=[warehouse_filter(lgnum)]
        )
        t301 = reader.read_table(
            "T301", fields=["LGNUM", "LGTYP", "LTYPT"], options=[warehouse_filter(lgnum)]
        )

    prefix = f"{lgnum}_{sap_date(request.date_from)}_{sap_date(request.date_to)}"
    paths = {
        "LTAK": write_csv(ltak, output_dir / f"{prefix}_LTAK.csv"),
        "LTAP": write_csv(ltap, output_dir / f"{prefix}_LTAP.csv"),
        "LAGP": write_csv(lagp, output_dir / f"{lgnum}_LAGP.csv"),
        "LQUA": write_csv(lqua, output_dir / f"{lgnum}_LQUA.csv"),
        "T301": write_csv(t301, output_dir / f"{lgnum}_T301.csv"),
    }
    return {
        "warehouse_number": lgnum,
        "date_from": request.date_from.isoformat(),
        "date_to": request.date_to.isoformat(),
        "transfer_orders": len(to_numbers),
        "ltap_items": len(ltap),
        "lagp_bins": len(lagp),
        "lqua_quants": len(lqua),
        **{f"{name.lower()}_path": str(path) for name, path in paths.items()},
    }
