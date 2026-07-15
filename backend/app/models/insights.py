from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


InsightSeverity = Literal["info", "positive", "warning", "anomaly"]
InsightCategory = Literal[
    "overview",
    "quality",
    "distribution",
    "relationship",
    "anomaly",
    "recommendation",
]


class InsightItem(BaseModel):
    id: str
    category: InsightCategory
    severity: InsightSeverity = "info"
    title: str
    statement: str = Field(description="Business-focused observation in plain language")
    evidence: str = Field(description="Supporting statistic without overstating causality")
    confidence: Literal["low", "medium", "high"] = "medium"
    related_columns: list[str] = Field(default_factory=list)


class InsightResult(BaseModel):
    file_id: str
    insights: list[InsightItem]
    anomalies: list[InsightItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    generator: Literal["rules", "llm", "hybrid"] = "rules"
    summary: dict[str, Any] = Field(default_factory=dict)
