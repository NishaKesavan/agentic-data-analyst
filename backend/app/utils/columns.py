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
    "fare",
    "qty",
    "quantity",
    "rating",
    "score",
    "days",
    "discount",
    "margin",
    "total",
    "age",
)

OUTCOME_HINTS = (
    "survived",
    "survival",
    "churn",
    "default",
    "converted",
    "conversion",
    "target",
    "label",
    "outcome",
    "success",
    "failed",
    "failure",
    "fraud",
    "attrition",
    "retained",
    "response",
    "clicked",
    "purchased",
    "y_true",
    "approved",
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
    "sex",
    "payment",
    "brand",
    "product",
    "embarked",
    "class",
    "pclass",
    "deck",
)

NOISE_HINTS = (
    "name",
    "ticket",
    "cabin",
    "description",
    "comment",
    "address",
    "email",
    "phone",
    "url",
    "path",
    "message",
    "notes",
    "fullname",
    "firstname",
    "lastname",
    "fullname",
)


def is_identifier_name(name: str) -> bool:
    cleaned = name.strip().lower().replace(" ", "_")
    if ID_NAME_PATTERN.search(cleaned):
        return True
    return cleaned.endswith("id") or cleaned.startswith("id_")


def looks_like_measure(name: str) -> bool:
    lowered = name.lower()
    return any(hint in lowered for hint in MEASURE_HINTS)


def looks_like_dimension(name: str) -> bool:
    lowered = name.lower()
    return any(hint in lowered for hint in DIMENSION_HINTS)


def looks_like_outcome(name: str) -> bool:
    lowered = name.lower().replace(" ", "_")
    return any(hint in lowered for hint in OUTCOME_HINTS)


def looks_like_noise(name: str) -> bool:
    lowered = name.lower().replace(" ", "_")
    return any(hint in lowered for hint in NOISE_HINTS)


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
        if not is_identifier_name(name):
            return False
    unique_ratio = unique_count / rows
    if unique_ratio >= 0.999 and is_identifier_name(name):
        return True
    if unique_ratio >= 0.999 and inferred_type in {"integer", "numeric", "float", None}:
        if not looks_like_measure(name) and not looks_like_dimension(name) and not looks_like_outcome(name):
            if inferred_type in {"integer", "numeric", "float"} or is_identifier_name(name):
                return True
    if is_identifier_name(name) and unique_ratio >= unique_ratio_threshold:
        return True
    if is_identifier_name(name) and unique_ratio >= 0.15 and unique_count > 50:
        return True
    return False


def is_noise_column(col: ColumnProfile, rows: int) -> bool:
    """High-cardinality text / name-like fields that pollute EDA and charts."""
    if rows <= 0:
        return False
    unique_ratio = col.unique_count / rows
    if looks_like_noise(col.name) and unique_ratio >= 0.25:
        return True
    if col.inferred_type in {"text", "categorical"} and unique_ratio >= 0.5 and col.unique_count > 40:
        return True
    return False


def is_binary_like(col: ColumnProfile) -> bool:
    return col.unique_count <= 2 or (col.inferred_type == "boolean")


def partition_columns(profile: DatasetProfile) -> dict[str, list[str]]:
    rows = max(profile.rows, 1)
    identifiers: list[str] = []
    noise: list[str] = []
    outcomes: list[str] = []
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
        if is_noise_column(col, rows):
            noise.append(col.name)
            continue
        if col.inferred_type == "datetime" or (
            any(token in col.name.lower() for token in ("date", "time", "timestamp"))
            and not is_identifier_name(col.name)
        ):
            datetimes.append(col.name)
            continue

        # Explicit / binary outcomes (survived, churn, …)
        if looks_like_outcome(col.name) and (
            is_binary_like(col) or col.inferred_type in {"boolean", "integer", "categorical", "numeric", "float"}
        ):
            outcomes.append(col.name)
            continue

        if col.inferred_type in {"numeric", "integer", "float"}:
            # Low-cardinality numerics are usually dimensions (pclass, …)
            if col.unique_count <= min(12, max(int(rows * 0.05), 4)) and not looks_like_measure(col.name):
                dimensions.append(col.name)
                continue
            if looks_like_measure(col.name) or col.unique_count > 15:
                measures.append(col.name)
            else:
                other_numeric.append(col.name)
            continue

        if col.inferred_type in {"categorical", "boolean", "text"} and col.unique_count <= min(
            30, max(int(rows * 0.3), 8)
        ):
            dimensions.append(col.name)
            continue

    measures.sort(key=lambda name: (0 if looks_like_measure(name) else 1, name))
    dimensions.sort(key=lambda name: (0 if looks_like_dimension(name) else 1, name))
    outcomes.sort(key=lambda name: (0 if looks_like_outcome(name) else 1, name))

    skip = set(identifiers) | set(noise)
    return {
        "identifiers": identifiers,
        "noise": noise,
        "outcomes": outcomes,
        "measures": [m for m in (measures or other_numeric) if m not in skip],
        "dimensions": [d for d in dimensions if d not in skip],
        "datetimes": datetimes,
        "other_numeric": other_numeric,
        "skip": sorted(skip),
    }


def primary_measure(parts: dict[str, list[str]]) -> str | None:
    measures = parts.get("measures") or []
    for preferred in ("revenue", "sales", "amount", "profit", "income", "fare"):
        for name in measures:
            if preferred in name.lower():
                return name
    return measures[0] if measures else None


def primary_outcome(parts: dict[str, list[str]]) -> str | None:
    outcomes = parts.get("outcomes") or []
    return outcomes[0] if outcomes else None


def analysis_target(parts: dict[str, list[str]]) -> str | None:
    """Prefer outcome (survived/churn); else primary business measure."""
    return primary_outcome(parts) or primary_measure(parts)


def is_rate_target(column: str, parts: dict[str, list[str]]) -> bool:
    return column in (parts.get("outcomes") or [])


def filter_non_identifier_profiles(
    profiles: Iterable[ColumnProfile],
    rows: int,
) -> list[ColumnProfile]:
    return [
        col
        for col in profiles
        if not is_identifier_column(col.name, unique_count=col.unique_count, rows=rows)
        and not is_noise_column(col, rows)
    ]


def coerce_datetime_series(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce", format="mixed")
