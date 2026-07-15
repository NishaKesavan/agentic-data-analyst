from fastapi import APIRouter

from app.api import (
    analysis,
    assets,
    cleaning,
    correlation,
    datasets,
    eda,
    execution,
    health,
    insights,
    outliers,
    report,
    upload,
    visualization,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(upload.router, tags=["upload"])
api_router.include_router(datasets.router, tags=["datasets"])
api_router.include_router(cleaning.router, tags=["cleaning"])
api_router.include_router(eda.router, tags=["eda"])
api_router.include_router(correlation.router, tags=["correlation"])
api_router.include_router(outliers.router, tags=["outliers"])
api_router.include_router(visualization.router, tags=["visualization"])
api_router.include_router(execution.router, tags=["execution"])
api_router.include_router(insights.router, tags=["insights"])
api_router.include_router(report.router, tags=["report"])
api_router.include_router(analysis.router, tags=["analysis"])
api_router.include_router(assets.router, tags=["assets"])
