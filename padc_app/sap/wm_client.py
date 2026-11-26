from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable, Iterable, Sequence

import pandas as pd

from padc_app.sap.rfc_reader import RfcTableReader, SapConnectionConfig, write_csv
from padc_app.sap.wm_extractor import (
    LAGP_FIELDS,
    LQUA_FIELDS,
    LTAK_FIELDS,
    LTAP_FIELDS,
    WmExtractionRequest,
    sap_date,
    warehouse_filter,
)


ReaderFactory = Callable[..., RfcTableReader]


@dataclass(frozen=True)
class SapWmDataset:
    warehouse_number: str
    date_from: date
    date_to: date
    ltak: pd.DataFrame
    ltap: pd.DataFrame
    lagp: pd.DataFrame
    lqua: pd.DataFrame
    t301: pd.DataFrame

    @property
    def transfer_order_count(self) -> int:
        if "TANUM" not in self.ltak.columns:
            return 0
        return int(
            self.ltak["TANUM"].astype(str).str.strip().replace("", pd.NA).dropna().nunique()
        )

    def write_csv(self, output_dir: str | Path) -> dict[str, Path]:
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        prefix = (
            f"{self.warehouse_number}_"
            f"{sap_date(self.date_from)}_{sap_date(self.date_to)}"
        )
        return {
            "LTAK": write_csv(self.ltak, output / f"{prefix}_LTAK.csv"),
            "LTAP": write_csv(self.ltap, output / f"{prefix}_LTAP.csv"),
            "LAGP": write_csv(self.lagp, output / f"{self.warehouse_number}_LAGP.csv"),
            "LQUA": write_csv(self.lqua, output / f"{self.warehouse_number}_LQUA.csv"),
            "T301": write_csv(self.t301, output / f"{self.warehouse_number}_T301.csv"),
        }


class SAPWMExtractor:
    """Reusable SAP WM extraction service.

    The class keeps RFC concerns separate from replay and optimization logic.
    It selects date-bounded transfer-order headers from LTAK, reads only their
    LTAP items, and obtains current LAGP/LQUA/T301 snapshots.

    A custom reader_factory can be supplied for tests or for a different
    RFC_READ_TABLE-compatible implementation.
    """

    def __init__(
        self,
        connection_config: SapConnectionConfig,
        *,
        function_name: str = "/SAPDS/RFC_READ_TABLE2",
        delimiter: str = "|",
        page_size: int = 5000,
        ltap_key_batch_size: int = 20,
        reader_factory: ReaderFactory = RfcTableReader,
    ) -> None:
        self.connection_config = connection_config
        self.function_name = function_name
        self.delimiter = delimiter
        self.page_size = page_size
        self.ltap_key_batch_size = ltap_key_batch_size
        self.reader_factory = reader_factory

    @classmethod
    def from_env(
        cls,
        *,
        env_prefix: str = "SAP_",
        function_name: str = "/SAPDS/RFC_READ_TABLE2",
        delimiter: str = "|",
        page_size: int = 5000,
        ltap_key_batch_size: int = 20,
    ) -> "SAPWMExtractor":
        return cls(
            SapConnectionConfig.from_env(env_prefix),
            function_name=function_name,
            delimiter=delimiter,
            page_size=page_size,
            ltap_key_batch_size=ltap_key_batch_size,
        )

    def _reader(self) -> RfcTableReader:
        return self.reader_factory(
            self.connection_config,
            function_name=self.function_name,
            delimiter=self.delimiter,
            page_size=self.page_size,
        )

    def get_ltak(
        self,
        warehouse_number: str,
        date_from: date,
        date_to: date,
    ) -> pd.DataFrame:
        request = WmExtractionRequest(
            warehouse_number=warehouse_number,
            date_from=date_from,
            date_to=date_to,
        )
        request.validate()
        options = [
            warehouse_filter(warehouse_number),
            f"AND BDATU >= '{sap_date(date_from)}'",
            f"AND BDATU <= '{sap_date(date_to)}'",
        ]
        with self._reader() as reader:
            return reader.read_table("LTAK", fields=LTAK_FIELDS, options=options)

    def get_ltap(
        self,
        warehouse_number: str,
        transfer_orders: Iterable[str],
    ) -> pd.DataFrame:
        values = [
            str(value).strip()
            for value in transfer_orders
            if str(value).strip()
        ]
        if not values:
            return pd.DataFrame(columns=LTAP_FIELDS)
        with self._reader() as reader:
            return reader.read_by_key_batches(
                table_name="LTAP",
                fields=LTAP_FIELDS,
                base_options=[warehouse_filter(warehouse_number)],
                key_field="TANUM",
                key_values=values,
                batch_size=self.ltap_key_batch_size,
            )

    def get_lagp(self, warehouse_number: str) -> pd.DataFrame:
        with self._reader() as reader:
            return reader.read_table(
                "LAGP",
                fields=LAGP_FIELDS,
                options=[warehouse_filter(warehouse_number)],
            )

    def get_lqua(self, warehouse_number: str) -> pd.DataFrame:
        with self._reader() as reader:
            return reader.read_table(
                "LQUA",
                fields=LQUA_FIELDS,
                options=[warehouse_filter(warehouse_number)],
            )

    def get_t301(self, warehouse_number: str) -> pd.DataFrame:
        with self._reader() as reader:
            return reader.read_table(
                "T301",
                fields=["LGNUM", "LGTYP", "LTYPT"],
                options=[warehouse_filter(warehouse_number)],
            )

    def extract_activity(
        self,
        warehouse_number: str,
        date_from: date,
        date_to: date,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        ltak = self.get_ltak(warehouse_number, date_from, date_to)
        to_numbers = (
            ltak.get("TANUM", pd.Series(dtype=str))
            .astype(str)
            .str.strip()
            .replace("", pd.NA)
            .dropna()
            .drop_duplicates()
            .tolist()
        )
        ltap = self.get_ltap(warehouse_number, to_numbers)
        return ltak, ltap

    def extract_dataset(
        self,
        warehouse_number: str,
        date_from: date,
        date_to: date,
    ) -> SapWmDataset:
        warehouse = warehouse_number.strip().upper()
        request = WmExtractionRequest(
            warehouse_number=warehouse,
            date_from=date_from,
            date_to=date_to,
        )
        request.validate()

        ltak, ltap = self.extract_activity(warehouse, date_from, date_to)
        return SapWmDataset(
            warehouse_number=warehouse,
            date_from=date_from,
            date_to=date_to,
            ltak=ltak,
            ltap=ltap,
            lagp=self.get_lagp(warehouse),
            lqua=self.get_lqua(warehouse),
            t301=self.get_t301(warehouse),
        )
