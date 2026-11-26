from __future__ import annotations

import re
from datetime import datetime, time
from pathlib import Path

import pandas as pd


def norm(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def load_table(path, max_rows=None):
    path = Path(path)
    if path.suffix.lower() in {".xlsx", ".xlsm"}:
        frame = pd.read_excel(path, nrows=max_rows, engine="openpyxl")
    else:
        frame = pd.read_csv(path, nrows=max_rows, dtype=str)
    frame.columns = [norm(column) for column in frame.columns]
    return frame


def col(frame, *aliases, default=""):
    for alias in aliases:
        key = norm(alias)
        if key in frame.columns:
            return frame[key]
    return pd.Series([default] * len(frame), index=frame.index)


def txt(series):
    return (
        series.fillna("")
        .astype(str)
        .str.strip()
        .replace({"nan": "", "None": "", "<NA>": ""})
    )


def num(series):
    return pd.to_numeric(series, errors="coerce").fillna(0)


def _parse_sap_date(value):
    if value is None or pd.isna(value):
        return pd.NaT

    if isinstance(value, (pd.Timestamp, datetime)):
        ts = pd.Timestamp(value)
        return ts.normalize() if 1900 <= ts.year <= 2200 else pd.NaT

    raw = str(value).strip()
    if not raw or raw.lower() in {"nan", "none", "nat", "00000000", "0"}:
        return pd.NaT

    digits = re.sub(r"\D", "", raw)
    if len(digits) == 8:
        parsed = pd.to_datetime(digits, format="%Y%m%d", errors="coerce")
        if not pd.isna(parsed) and 1900 <= parsed.year <= 2200:
            return parsed.normalize()

    parsed = pd.to_datetime(raw, errors="coerce")
    if not pd.isna(parsed) and 1900 <= parsed.year <= 2200:
        return parsed.normalize()

    try:
        numeric = float(raw)
    except Exception:
        return pd.NaT

    if 1 <= numeric <= 200000:
        parsed = pd.Timestamp("1899-12-30") + pd.to_timedelta(numeric, unit="D")
        if 1900 <= parsed.year <= 2200:
            return parsed.normalize()

    return pd.NaT


def _parse_sap_time_seconds(value):
    if value is None or pd.isna(value):
        return 0

    if isinstance(value, time):
        return value.hour * 3600 + value.minute * 60 + value.second

    if isinstance(value, (pd.Timestamp, datetime)):
        return value.hour * 3600 + value.minute * 60 + value.second

    raw = str(value).strip()
    if not raw or raw.lower() in {"nan", "none", "nat"}:
        return 0

    if ":" in raw:
        m = re.match(r"^\s*(\d{1,2}):(\d{2}):(\d{2})", raw)
        if m:
            h, mi, s = map(int, m.groups())
            if h < 24 and mi < 60 and s < 60:
                return h * 3600 + mi * 60 + s
        return 0

    try:
        numeric = float(raw)
    except Exception:
        numeric = None

    if numeric is not None and 0 <= numeric < 1:
        return int(round(numeric * 86400)) % 86400

    digits = re.sub(r"\D", "", raw.split(".")[0])
    if digits:
        padded = digits.zfill(6)
        if len(padded) == 6:
            h = int(padded[:2])
            mi = int(padded[2:4])
            s = int(padded[4:6])
            if h < 24 and mi < 60 and s < 60:
                return h * 3600 + mi * 60 + s

    return 0


def dt(date_series, time_series):
    results = []
    for d, t in zip(date_series, time_series):
        parsed = _parse_sap_date(d)
        if pd.isna(parsed):
            results.append(pd.NaT)
        else:
            results.append(parsed + pd.Timedelta(seconds=_parse_sap_time_seconds(t)))
    return pd.Series(results, index=date_series.index, dtype="datetime64[ns]")
