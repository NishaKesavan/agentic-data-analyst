"""Domain services."""

__all__ = [
    "upload_service",
    "dataset_inspector",
    "eda_service",
    "feature_relationship_service",
    "secure_code_runner",
]


def __getattr__(name: str):
    if name == "upload_service" or name == "UploadService":
        from app.services.upload import UploadService, upload_service

        return UploadService if name == "UploadService" else upload_service
    if name == "dataset_inspector" or name == "DatasetInspector":
        from app.services.inspector import DatasetInspector, dataset_inspector

        return DatasetInspector if name == "DatasetInspector" else dataset_inspector
    if name == "eda_service" or name == "EDAService":
        from app.services.eda import EDAService, eda_service

        return EDAService if name == "EDAService" else eda_service
    if name == "feature_relationship_service" or name == "FeatureRelationshipService":
        from app.services.feature_relationships import (
            FeatureRelationshipService,
            feature_relationship_service,
        )

        return (
            FeatureRelationshipService
            if name == "FeatureRelationshipService"
            else feature_relationship_service
        )
    if name == "secure_code_runner" or name == "SecureCodeRunner":
        from app.services.code_runner import SecureCodeRunner, secure_code_runner

        return SecureCodeRunner if name == "SecureCodeRunner" else secure_code_runner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
