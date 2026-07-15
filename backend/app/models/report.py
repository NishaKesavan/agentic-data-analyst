from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.cleaning import CleaningChangeSummary
from app.models.correlation import CorrelationResult
from app.models.dataset import DatasetProfile
from app.models.eda import EDAResult
from app.models.execution import CodeExecutionResult
from app.models.insights import InsightResult
from app.models.outliers import FeatureRelationshipResult, OutlierResult
from app.models.visualization import VisualizationPlan


class ReportRequest(BaseModel):
    formats: list[Literal["markdown", "html", "pdf"]] = Field(
        default_factory=lambda: ["markdown", "html", "pdf"]
    )
    include_charts: bool = True
    run_pipeline: bool = Field(
        default=True,
        description="If true, gather profile/EDA/correlations/plan/insights automatically",
    )
    title: str | None = None
    cleaning: CleaningChangeSummary | None = Field(
        default=None,
        description="Optional cleaning summary to include in the report",
    )


class ReportSection(BaseModel):
    id: str
    title: str
    content_markdown: str


class ReportArtifact(BaseModel):
    format: Literal["markdown", "html", "pdf"]
    path: str
    size_bytes: int


class ReportResult(BaseModel):
    file_id: str
    title: str
    sections: list[ReportSection]
    artifacts: list[ReportArtifact]
    chart_paths: list[str] = Field(default_factory=list)
    generator: Literal["rules", "llm", "hybrid"] = "rules"
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnalysisBundle(BaseModel):
    """Optional precomputed inputs for report assembly."""

    profile: DatasetProfile | None = None
    cleaning: CleaningChangeSummary | None = None
    eda: EDAResult | None = None
    correlations: CorrelationResult | None = None
    visualization_plan: VisualizationPlan | None = None
    execution: CodeExecutionResult | None = None
    insights: InsightResult | None = None
    outliers: OutlierResult | None = None
    feature_relationships: FeatureRelationshipResult | None = None
