"""API endpoints for ML model training, evaluation, comparison, persistence, and churn prediction."""

from fastapi import APIRouter, Body, Query, Request

from app.db.repository import DatasetRepository, ModelRepository
from app.schemas.ml import (
    BulkPredictionRequest,
    BulkPredictionResponse,
    CustomerRiskSummaryResponse,
    FeatureImportanceResponse,
    ModelHistoryResponse,
    ModelTrainRequest,
    SinglePredictionRequest,
    SinglePredictionResponse,
    TrainComparisonResponse,
    TrainedModelSummary,
)
from app.services.dataset_loader import DatasetLoaderService
from app.services.ml_engine import MlService

router = APIRouter(prefix="/api/ml", tags=["Machine Learning & Churn Prediction"])


def _get_service(request: Request) -> MlService:
    settings = request.app.state.settings
    dataset_repo = DatasetRepository(settings.db_path)
    model_repo = ModelRepository(settings.db_path)
    loader = DatasetLoaderService(settings, dataset_repo)
    return MlService(settings, loader, dataset_repo, model_repo)


@router.post("/train", response_model=TrainComparisonResponse, status_code=201)
def train_models(
    request: Request,
    payload: ModelTrainRequest | None = Body(default=None),
) -> TrainComparisonResponse:
    """Train and compare churn classifiers using a stratified zero-leakage pipeline."""
    service = _get_service(request)
    return service.train_and_compare(payload or ModelTrainRequest())


@router.get("/models", response_model=ModelHistoryResponse)
def list_models(
    request: Request,
    dataset_id: int | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
) -> ModelHistoryResponse:
    """List trained model run history stored in SQLite."""
    service = _get_service(request)
    return service.get_history(dataset_id=dataset_id, limit=limit)


@router.get("/models/active", response_model=TrainedModelSummary)
def get_active_model(request: Request) -> TrainedModelSummary:
    """Retrieve full evaluation metrics and curves for the currently active model."""
    service = _get_service(request)
    return service.get_active_model_details()


@router.get("/models/{run_id}", response_model=TrainedModelSummary)
def get_model_details(run_id: int, request: Request) -> TrainedModelSummary:
    """Retrieve full evaluation metrics, confusion matrix, and curves for a trained model."""
    service = _get_service(request)
    return service.get_model_details(run_id)


@router.post("/models/{run_id}/activate", response_model=TrainedModelSummary)
def activate_model(run_id: int, request: Request) -> TrainedModelSummary:
    """Set a specific trained model run as the active scoring model."""
    service = _get_service(request)
    return service.activate_model(run_id)


@router.get("/comparison/{batch_id}", response_model=TrainComparisonResponse)
def get_batch_comparison(batch_id: str, request: Request) -> TrainComparisonResponse:
    """Retrieve side-by-side comparison metrics for a training batch."""
    service = _get_service(request)
    return service.get_batch_comparison(batch_id)


@router.get("/feature-importance", response_model=FeatureImportanceResponse)
def get_active_feature_importance(request: Request) -> FeatureImportanceResponse:
    """Retrieve feature and column-level importance for the active model."""
    service = _get_service(request)
    return service.get_feature_importance(run_id=None)


@router.get("/models/{run_id}/feature-importance", response_model=FeatureImportanceResponse)
def get_model_feature_importance(run_id: int, request: Request) -> FeatureImportanceResponse:
    """Retrieve feature and column-level importance for a specific trained model."""
    service = _get_service(request)
    return service.get_feature_importance(run_id=run_id)


@router.post("/predict/single", response_model=SinglePredictionResponse)
def predict_single_customer(
    request: Request,
    payload: SinglePredictionRequest,
) -> SinglePredictionResponse:
    """Predict churn probability, risk level, and local feature explanations for one customer."""
    service = _get_service(request)
    return service.predict_single(payload.customer, model_run_id=payload.model_run_id)


@router.post("/predict/bulk", response_model=BulkPredictionResponse)
def predict_bulk_customers(
    request: Request,
    payload: BulkPredictionRequest,
) -> BulkPredictionResponse:
    """Predict churn probabilities and risk tiers for multiple customer records."""
    service = _get_service(request)
    return service.predict_bulk(payload.customers, model_run_id=payload.model_run_id)


@router.get("/risk-summary", response_model=CustomerRiskSummaryResponse)
def get_customer_risk_summary(
    request: Request,
    dataset_id: int | None = Query(default=None),
    model_run_id: int | None = Query(default=None),
    top_n: int = Query(default=20, ge=1, le=100),
) -> CustomerRiskSummaryResponse:
    """Score the active dataset and summarize Low/Medium/High churn risk exposure."""
    service = _get_service(request)
    return service.get_customer_risk_summary(
        dataset_id=dataset_id,
        model_run_id=model_run_id,
        top_n=top_n,
    )
