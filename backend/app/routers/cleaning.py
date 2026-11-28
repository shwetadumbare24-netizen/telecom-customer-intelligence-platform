"""API endpoints for Non-Destructive Data Cleaning, audit history, and downloads."""

from fastapi import APIRouter, Body, Query, Request
from fastapi.responses import Response

from app.db.repository import CleaningRepository, DatasetRepository
from app.schemas.cleaning import (
    CleaningHistoryItem,
    CleaningHistoryResponse,
    CleaningRunRequest,
    CleaningRunResponse,
)
from app.services.cleaning_engine import CleaningService
from app.services.dataset_loader import DatasetLoaderService

router = APIRouter(prefix="/api/cleaning", tags=["Cleaning"])


def _get_service(request: Request) -> CleaningService:
    settings = request.app.state.settings
    dataset_repo = DatasetRepository(settings.db_path)
    cleaning_repo = CleaningRepository(settings.db_path)
    loader = DatasetLoaderService(settings, dataset_repo)
    return CleaningService(settings, loader, dataset_repo, cleaning_repo)


@router.post("/run", response_model=CleaningRunResponse, status_code=201)
def run_cleaning(
    request: Request,
    payload: CleaningRunRequest | None = Body(default=None),
) -> CleaningRunResponse:
    """Run non-destructive data cleaning on the specified or active dataset."""
    service = _get_service(request)
    if payload is None:
        return service.run_cleaning()
    return service.run_cleaning(dataset_id=payload.dataset_id, options=payload.options)


@router.get("/history", response_model=CleaningHistoryResponse)
def list_cleaning_history(
    request: Request,
    dataset_id: int | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
) -> CleaningHistoryResponse:
    """List persisted non-destructive cleaning runs."""
    service = _get_service(request)
    return service.get_history(dataset_id=dataset_id, limit=limit)


@router.get("/runs/{run_id}", response_model=CleaningHistoryItem)
def get_cleaning_run(run_id: int, request: Request) -> CleaningHistoryItem:
    """Retrieve a specific cleaning run audit record."""
    service = _get_service(request)
    return service.get_run(run_id)


@router.get("/datasets/{dataset_id}/download")
def download_dataset(
    dataset_id: int,
    request: Request,
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
) -> Response:
    """Download a registered (typically cleaned) dataset as CSV or Excel."""
    service = _get_service(request)
    content, filename, media_type = service.export_dataset_bytes(dataset_id, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
