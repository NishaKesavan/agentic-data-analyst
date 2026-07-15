from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


ChartType = Literal[
    "histogram",
    "box",
    "bar",
    "pie",
    "line",
    "scatter",
    "heatmap",
    "grouped_bar",
]


class ChartSpec(BaseModel):
    chart_id: str
    chart_type: ChartType
    title: str
    x: str | None = None
    y: str | None = None
    color: str | None = None
    aggregation: str | None = None
    rationale: str
    priority: int = Field(default=1, ge=1, le=5)
    data_columns: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)


class VisualizationPlan(BaseModel):
    file_id: str
    charts: list[ChartSpec]
    planner: Literal["rules", "llm"] = "rules"
    notes: list[str] = Field(default_factory=list)


class CodeGenerationRequest(BaseModel):
    plan: VisualizationPlan | None = None
    chart_ids: list[str] | None = Field(
        default=None,
        description="Optional subset of chart_ids from the plan to generate",
    )
    output_format: Literal["html", "png", "both"] = "html"


class GeneratedChartCode(BaseModel):
    chart_id: str
    chart_type: ChartType
    title: str
    code: str
    output_path: str
    rationale: str


class CodeGenerationResult(BaseModel):
    file_id: str
    figures_dir: str
    codes: list[GeneratedChartCode]
    combined_script: str
    generator: Literal["templates", "llm"] = "templates"
