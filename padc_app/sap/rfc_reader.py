from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd

try:
    from pyrfc import Connection
except ImportError:
    Connection = None  # type: ignore[assignment]


LOGGER = logging.getLogger(__name__)


class SapExtractionError(RuntimeError):
    """Raised when an SAP RFC extraction cannot be completed safely."""


@dataclass(frozen=True)
class SapConnectionConfig:
    user: str
    passwd: str
    ashost: str
    sysnr: str
    client: str
    lang: str = "EN"

    @classmethod
    def from_env(cls, prefix: str = "SAP_") -> "SapConnectionConfig":
        values = {
            "user": os.getenv(f"{prefix}USER", ""),
            "passwd": os.getenv(f"{prefix}PASSWD", ""),
            "ashost": os.getenv(f"{prefix}ASHOST", ""),
            "sysnr": os.getenv(f"{prefix}SYSNR", ""),
            "client": os.getenv(f"{prefix}CLIENT", ""),
            "lang": os.getenv(f"{prefix}LANG", "EN"),
        }
        missing = [
            key for key in ("user", "passwd", "ashost", "sysnr", "client")
            if not values[key]
        ]
        if missing:
            raise SapExtractionError(
                "Missing SAP connection environment variables: "
                + ", ".join(f"{prefix}{name.upper()}" for name in missing)
            )
        return cls(**values)

    def as_dict(self) -> dict[str, str]:
        return {
            "user": self.user,
            "passwd": self.passwd,
            "ashost": self.ashost,
            "sysnr": self.sysnr,
            "client": self.client,
            "lang": self.lang,
        }


class RfcTableReader:
    """Paged, metadata-aware wrapper around /SAPDS/RFC_READ_TABLE2.

    SAP releases and custom RFC_READ_TABLE implementations can expose different
    fields. Before requesting data, this reader obtains the live table metadata
    and removes fields that are not present. Missing optional fields are logged
    and written to `metadata_warnings`; they no longer abort an extraction.
    """

    def __init__(
        self,
        connection_config: SapConnectionConfig,
        function_name: str = "/SAPDS/RFC_READ_TABLE2",
        delimiter: str = "|",
        page_size: int = 5000,
        max_option_length: int = 72,
    ) -> None:
        if Connection is None:
            raise SapExtractionError(
                "pyrfc is not installed. Install SAP NW RFC SDK and pyrfc "
                "before using live extraction."
            )
        self.connection_config = connection_config
        self.function_name = function_name
        self.delimiter = delimiter
        self.page_size = page_size
        self.max_option_length = max_option_length
        self._connection = None
        self._field_cache: dict[str, list[str]] = {}
        self.metadata_warnings: dict[str, list[str]] = {}

    def __enter__(self) -> "RfcTableReader":
        self._connection = Connection(**self.connection_config.as_dict())
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()

    def close(self) -> None:
        if self._connection is not None:
            try:
                self._connection.close()
            finally:
                self._connection = None

    @staticmethod
    def quote(value: object) -> str:
        return str(value).replace("'", "''")

    def _validate_options(self, options: Sequence[str]) -> None:
        oversized = [line for line in options if len(line) > self.max_option_length]
        if oversized:
            raise ValueError(
                f"SAP option line exceeds {self.max_option_length} characters: "
                f"{oversized[0]!r}"
            )

    def get_table_fields(self, table_name: str, refresh: bool = False) -> list[str]:
        """Return fields exposed by the connected SAP table/view.

        The call requests metadata only and therefore does not read table rows.
        """
        if self._connection is None:
            raise SapExtractionError(
                "RfcTableReader must be used inside a context manager."
            )

        table = table_name.strip().upper()
        if not refresh and table in self._field_cache:
            return self._field_cache[table]

        result = self._connection.call(
            self.function_name,
            QUERY_TABLE=table,
            FIELDS=[],
            OPTIONS=[],
            ROWCOUNT=0,
            ROWSKIPS=0,
            DELIMITER=self.delimiter,
            NO_DATA="X",
        )
        fields = [
            str(item.get("FIELDNAME", "")).strip().upper()
            for item in result.get("FIELDS", [])
            if str(item.get("FIELDNAME", "")).strip()
        ]
        if not fields:
            raise SapExtractionError(
                f"SAP returned no field metadata for table {table}. "
                f"Verify table authorization and {self.function_name} behavior."
            )
        self._field_cache[table] = fields
        return fields

    def resolve_fields(
        self,
        table_name: str,
        requested_fields: Sequence[str] | None,
    ) -> tuple[list[str], list[str]]:
        available = set(self.get_table_fields(table_name))
        if not requested_fields:
            return sorted(available), []

        requested = [str(field).strip().upper() for field in requested_fields]
        valid = [field for field in requested if field in available]
        missing = [field for field in requested if field not in available]

        if missing:
            table = table_name.strip().upper()
            self.metadata_warnings[table] = missing
            LOGGER.warning(
                "%s fields not available in SAP and will be skipped: %s",
                table,
                ", ".join(missing),
            )
        if not valid:
            raise SapExtractionError(
                f"None of the requested fields are valid for {table_name}: "
                + ", ".join(requested)
            )
        return valid, missing

    def read_table(
        self,
        table_name: str,
        fields: Sequence[str] | None = None,
        options: Sequence[str] | None = None,
        rowcount: int | None = None,
    ) -> pd.DataFrame:
        if self._connection is None:
            raise SapExtractionError(
                "RfcTableReader must be used inside a context manager."
            )

        requested_fields, _ = self.resolve_fields(table_name, fields)
        query_options = list(options or [])
        self._validate_options(query_options)

        all_records: list[dict[str, str]] = []
        rowskips = 0
        remaining = rowcount
        field_names: list[str] | None = None

        while True:
            fetch_size = (
                self.page_size
                if remaining is None
                else min(self.page_size, remaining)
            )
            if fetch_size <= 0:
                break

            result = self._connection.call(
                self.function_name,
                QUERY_TABLE=table_name,
                FIELDS=[
                    {"FIELDNAME": field}
                    for field in requested_fields
                ],
                OPTIONS=[{"TEXT": line} for line in query_options],
                ROWCOUNT=fetch_size,
                ROWSKIPS=rowskips,
                DELIMITER=self.delimiter,
                NO_DATA="",
            )

            output_table_name = str(result.get("OUT_TABLE", "")).strip()
            rows = result.get(output_table_name, []) if output_table_name else []
            if field_names is None:
                field_names = [
                    str(item.get("FIELDNAME", "")).strip()
                    for item in result.get("FIELDS", [])
                ]
                if not field_names:
                    field_names = requested_fields

            for row in rows:
                values = str(row.get("WA", "")).split(self.delimiter)
                if len(values) < len(field_names):
                    values.extend([""] * (len(field_names) - len(values)))
                all_records.append(dict(zip(field_names, values)))

            fetched = len(rows)
            rowskips += fetched
            if remaining is not None:
                remaining -= fetched
            if fetched < fetch_size:
                break

        return pd.DataFrame(all_records, columns=field_names or requested_fields)

    def read_by_key_batches(
        self,
        table_name: str,
        fields: Sequence[str],
        base_options: Sequence[str],
        key_field: str,
        key_values: Iterable[str],
        batch_size: int = 20,
    ) -> pd.DataFrame:
        values = [
            str(value).strip()
            for value in key_values
            if str(value).strip()
        ]
        frames: list[pd.DataFrame] = []
        for offset in range(0, len(values), batch_size):
            batch = values[offset: offset + batch_size]
            options = list(base_options)
            options.append("AND (")
            for index, value in enumerate(batch):
                suffix = " OR" if index < len(batch) - 1 else ""
                options.append(
                    f"{key_field} = '{self.quote(value)}'{suffix}"
                )
            options.append(")")
            frames.append(
                self.read_table(
                    table_name,
                    fields=fields,
                    options=options,
                )
            )
        return (
            pd.concat(frames, ignore_index=True)
            if frames
            else pd.DataFrame(columns=fields)
        )


def write_csv(frame: pd.DataFrame, path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    return output
