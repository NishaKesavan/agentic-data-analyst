from __future__ import annotations

import re
from typing import Iterable

import pandas as pd

from app.models.dataset import ColumnProfile, DatasetProfile

ID_NAME_PATTERN = re.compile(
    r"(^id$|_id$|^id_|uuid|guid|primary_key|^pk$|_key$|^key_|code$|_code$|hash|token)",
    re.IGNORECASE,
)

MEASURE_HINTS = (
    "revenue",
    "sales",
    "amount",
    "profit",
    "income",
    "spend",
    "spending",
    "price",
    "cost",
    "qty",
    "quantity",
    "rating",
    "score",
    "days",
    "discount",
    "margin",
    "total",
)

DIMENSION_HINTS = (
    "category",
    "region",
    "country",
    "state",
    "city",
    "segment",
    "channel",
    "method",
    "type",
    "status",
    "gender",
    "payment",
    "brand",
    "product",
)


def is_identifier_name(name: str) -> bool:
    cleaned = name.strip().lower().replace(" ", "_")
    if ID_NAME_PATTERN.search(cleaned):
        return True
    return cleaned.endswith("id") or cleaned.startswith("id_")


def is_identifier_column(
    name: str,
    *,
    unique_count: int,
    rows: int,
    unique_ratio_threshold: float = 0.95,
    inferred_type: str | None = None,
) -> bool:
    """
    Treat a column as an identifier when uniqueness is very high and the name
    looks like an id/key/code, or when every value is unique (surrogate key).

    Datetime / date-named columns are never treated as IDs solely due to uniqueness.
    """
    if rows <= 0:
        return False
    lowered = name.strip().lower()
    if inferred_type == "datetime" or any(
        token in lowered for token in ("date", "time", "timestamp", "month", "year")
    ):
        # Only treat as ID if name clearly says id/key (e.g. date_id)
        if not is_identifier_name(name):
            return False
        # date_id still qualifies below
    unique_ratio = unique_count / rows
    if unique_ratio >= 0.999 and is_identifier_name(name):
        return True
    if unique_ratio >= 0.999 and inferred_type in {"integer", "numeric", "float", None}:
        # Surrogate keys are usually integer-like without measure/dimension names
        if not looks_like_measure(name) and not looks_like_dimension(name):
            # Avoid classifying freeform unique text as ID unless name suggests it
            if inferred_type in {"integer", "numeric", "float"} or is_identifier_name(name):
                return True
    if is_identifier_name(name) and unique_ratio >= unique_ratio_threshold:
        return True
    # customer_id style: name says id and cardinality is still high relative to n
    if is_identifier_name(name) and unique_ratio >= 0.15 and unique_count > 50:
        return True
    return False


def looks_like_measure(name: str) -> bool:
    lowered = name.lower()
    return any(hint in lowered for hint in MEASURE_HINTS)


def looks_like_dimension(name: str) -> bool:
    lowered = name.lower()
    return any(hint in lowered for hint in DIMENSION_HINTS)


def partition_columns(profile: DatasetProfile) -> dict[str, list[str]]:
    rows = max(profile.rows, 1)
    identifiers: list[str] = []
    measures: list[str] = []
    dimensions: list[str] = []
    datetimes: list[str] = []
    other_numeric: list[str] = []

    for col in profile.column_profiles:
        if is_identifier_column(
            col.name,
            unique_count=col.unique_count,
            rows=rows,
            inferred_type=col.inferred_type,
        ):
            identifiers.append(col.name)
            continue
        if col.inferred_type == "datetime" or (
            any(token in col.name.lower() for token in ("date", "time", "timestamp"))
            and not is_identifier_name(col.name)
        ):
            datetimes.append(col.name)
            continue
        if col.inferred_type in {"numeric", "integer", "float"}:
            if looks_like_measure(col.name) or col.unique_count > 15:
                measures.append(col.name)
            else:
                other_numeric.append(col.name)
            continue
        if col.inferred_type in {"categorical", "boolean", "text"} and col.unique_count <= min(30, max(int(rows * 0.3), 8)):
            dimensions.append(col.name)
            continue

    # Promote likely business measures to front
    measures.sort(key=lambda name: (0 if looks_like_measure(name) else 1, name))
    dimensions.sort(key=lambda name: (0 if looks_like_dimension(name) else 1, name))

    return {
        "identifiers": identifiers,
        "measures": measures or other_numeric,
        "dimensions": dimensions,
        "datetimes": datetimes,
        "other_numeric": other_numeric,
    }


def primary_measure(parts: dict[str, list[str]]) -> str | None:
    measures = parts.get("measures") or []
    for preferred in ("revenue", "sales", "amount", "profit", "income"):
        for name in measures:
            if preferred in name.lower():
                return name
    return measures[0] if measures else None


def filter_non_identifier_profiles(
    profiles: Iterable[ColumnProfile],
    rows: int,
) -> list[ColumnProfile]:
    return [
        col
        for col in profiles
        if not is_identifier_column(col.name, unique_count=col.unique_count, rows=rows)
    ]


def coerce_datetime_series(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce", format="mixed")
