"""Domain models for API request/response payloads."""

from app.models.cleaning import (
    CleaningChangeSummary,
    CleaningConfig,
    CleaningResult,
    TransformationLog,
)
from app.models.correlation import CorrelationPair, CorrelationResult
from app.models.dataset import ColumnProfile, DatasetProfile
from app.models.eda import CategoricalEDA, EDAResult, NumericEDA
from app.models.execution import CodeExecutionRequest, CodeExecutionResult
from app.models.insights import InsightItem, InsightResult
from app.models.outliers import FeatureRelationshipResult, OutlierColumnReport, OutlierResult
from app.models.report import ReportRequest, ReportResult
from app.models.upload import UploadMetadata
from app.models.visualization import (
    ChartSpec,
    CodeGenerationRequest,
    CodeGenerationResult,
    VisualizationPlan,
)

__all__ = [
    "UploadMetadata",
    "ColumnProfile",
    "DatasetProfile",
    "CleaningConfig",
    "CleaningChangeSummary",
    "CleaningResult",
    "TransformationLog",
    "NumericEDA",
    "CategoricalEDA",
    "EDAResult",
    "CorrelationPair",
    "CorrelationResult",
    "OutlierColumnReport",
    "OutlierResult",
    "FeatureRelationshipResult",
    "ChartSpec",
    "VisualizationPlan",
    "CodeGenerationRequest",
    "CodeGenerationResult",
    "CodeExecutionRequest",
    "CodeExecutionResult",
    "InsightItem",
    "InsightResult",
    "ReportRequest",
    "ReportResult",
]
