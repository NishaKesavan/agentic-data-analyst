from fastapi import APIRouter, Query

from app.agents.code_generator import code_generator
from app.agents.visualization_planner import visualization_planner
from app.models.visualization import (
    CodeGenerationRequest,
    CodeGenerationResult,
    VisualizationPlan,
)

router = APIRouter(prefix="/datasets")


@router.post("/{file_id}/visualization-plan", response_model=VisualizationPlan)
async def create_visualization_plan(
    file_id: str,
    max_charts: int = Query(default=8, ge=1, le=20),
) -> VisualizationPlan:
    """Recommend chart types with structured specs and rationales."""
    return visualization_planner.plan_file(file_id, max_charts=max_charts)


@router.post("/{file_id}/generate-code", response_model=CodeGenerationResult)
async def generate_plotly_code(
    file_id: str,
    request: CodeGenerationRequest | None = None,
) -> CodeGenerationResult:
    """Convert visualization specs into executable Plotly Python code."""
    return code_generator.generate_for_file(file_id, request=request)
