from __future__ import annotations

from dataclasses import dataclass, asdict
import re
from typing import Optional

BIN_PATTERN = re.compile(
    r"^(?P<zone>[A-Za-z])"
    r"(?P<aisle>\d{2})"
    r"(?P<column>\d{2})"
    r"(?P<row>\d{2})"
    r"(?P<suffix>[A-Za-z0-9]*)$"
)

@dataclass(frozen=True)
class ParsedWarehouseBin:
    raw_bin: str
    zone: str
    aisle: int
    aisle_code: str
    aisle_pair: int
    side: str
    column: int
    column_code: str
    row: int
    row_code: str
    suffix: str
    parse_status: str = "PARSED"

    def to_dict(self):
        return asdict(self)

def parse_warehouse_bin(storage_bin: str | None) -> Optional[ParsedWarehouseBin]:
    if storage_bin is None:
        return None

    raw = str(storage_bin).strip().upper()
    match = BIN_PATTERN.match(raw)
    if not match:
        return None

    zone = match.group("zone")
    aisle = int(match.group("aisle"))
    column = int(match.group("column"))
    row = int(match.group("row"))
    suffix = match.group("suffix") or ""

    side = "LEFT" if aisle % 2 == 0 else "RIGHT"
    aisle_pair = (aisle + 1) // 2

    return ParsedWarehouseBin(
        raw_bin=raw,
        zone=zone,
        aisle=aisle,
        aisle_code=f"{aisle:02d}",
        aisle_pair=aisle_pair,
        side=side,
        column=column,
        column_code=f"{column:02d}",
        row=row,
        row_code=f"{row:02d}",
        suffix=suffix,
    )
