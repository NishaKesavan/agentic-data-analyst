from fastapi import APIRouter

from app.agents.outlier import outlier_agent
from app.models.outliers import FeatureRelationshipResult, OutlierResult
from app.services.feature_relationships import feature_relationship_service

router = APIRouter(prefix="/api/datasets")


@router.get("/{file_id}/outliers", response_model=OutlierResult)
async def run_outliers(file_id: str) -> OutlierResult:
    return outlier_agent.analyze_file(file_id)


@router.get("/{file_id}/feature-relationships", response_model=FeatureRelationshipResult)
async def run_feature_relationships(file_id: str) -> FeatureRelationshipResult:
    return feature_relationship_service.analyze_file(file_id)
