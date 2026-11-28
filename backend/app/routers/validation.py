"""API endpoints for running Data Validation Engine checks and inspecting history."""

from fastapi import APIRouter, Body, Query, Request

from app.db.repository import DatasetRepository, ValidationRepository
from app.schemas.validation import (
    ValidationHistoryResponse,
    ValidationRunRequest,
    ValidationRunResponse,
)
from app.services.dataset_loader import DatasetLoaderService
from app.services.validation_engine import ValidationService

router = APIRouter(prefix="/api/validation", tags=["Validation"])


def _get_service(request: Request) -> ValidationService:
    settings = request.app.state.settings
    dataset_repo = DatasetRepository(settings.db_path)
    validation_repo = ValidationRepository(settings.db_path)
    loader = DatasetLoaderService(settings, dataset_repo)
    return ValidationService(loader, dataset_repo, validation_repo)


@router.post("/run", response_model=ValidationRunResponse)
def run_validation(
    request: Request,
    payload: ValidationRunRequest | None = Body(default=None),
) -> ValidationRunResponse:
    """Run data validation & column profiling on the specified or active dataset."""
    service = _get_service(request)
    dataset_id = payload.dataset_id if payload else None
    return service.run_validation(dataset_id=dataset_id)


@router.get("/latest", response_model=ValidationRunResponse)
def get_latest_validation(
    request: Request,
    dataset_id: int | None = Query(default=None),
    auto_run: bool = Query(default=False),
) -> ValidationRunResponse:
    """Get the latest persisted validation run, optionally running validation if missing."""
    service = _get_service(request)
    return service.get_latest_run(dataset_id=dataset_id, auto_run=auto_run)


@router.get("/history", response_model=ValidationHistoryResponse)
def list_validation_history(
    request: Request,
    dataset_id: int | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
) -> ValidationHistoryResponse:
    """List persisted validation runs."""
    service = _get_service(request)
    return service.get_history(dataset_id=dataset_id, limit=limit)


@router.get("/runs/{run_id}", response_model=ValidationRunResponse)
def get_validation_run(run_id: int, request: Request) -> ValidationRunResponse:
    """Retrieve a specific validation run by ID."""
    service = _get_service(request)
    return service.get_run(run_id)
