"""Dataset ingestion, discovery, preview, and activation API endpoints."""

from fastapi import APIRouter, File, Form, Query, Request, UploadFile

from app.db.repository import DatasetRepository
from app.schemas.dataset import (
    DatasetColumnsResponse,
    DatasetListResponse,
    DatasetMetadata,
    DatasetPreviewResponse,
    DatasetUploadResponse,
    DefaultDatasetStatusResponse,
)
from app.services.dataset_loader import DatasetLoaderService, DatasetNotFoundError

router = APIRouter(prefix="/api/datasets", tags=["Datasets"])


def _get_loader(request: Request) -> tuple[DatasetRepository, DatasetLoaderService]:
    settings = request.app.state.settings
    repo = DatasetRepository(settings.db_path)
    return repo, DatasetLoaderService(settings, repo)


@router.get("", response_model=DatasetListResponse)
def list_datasets(request: Request) -> DatasetListResponse:
    """List all registered datasets (raw, uploaded, and cleaned)."""
    repo, _ = _get_loader(request)
    records = repo.list_all()
    active = repo.get_active()
    return DatasetListResponse(
        datasets=[DatasetMetadata(**row) for row in records],
        active_dataset_id=active["id"] if active else None,
        total_count=len(records),
    )


@router.get("/default-status", response_model=DefaultDatasetStatusResponse)
def get_default_dataset_status(request: Request) -> DefaultDatasetStatusResponse:
    """Check whether the manual raw IBM Telco CSV is present and registered."""
    _, loader = _get_loader(request)
    return loader.get_default_status()


@router.post("/scan-raw", response_model=DefaultDatasetStatusResponse)
def scan_raw_dataset(request: Request) -> DefaultDatasetStatusResponse:
    """Scan backend/data/raw/ for the IBM Telco dataset and register it if present."""
    _, loader = _get_loader(request)
    return loader.get_default_status()


@router.post("/upload", response_model=DatasetUploadResponse, status_code=201)
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    activate: bool = Form(default=True),
) -> DatasetUploadResponse:
    """Upload and validate a CSV or Excel dataset."""
    _, loader = _get_loader(request)
    return await loader.ingest_upload(file, dataset_name=name, activate=activate)


@router.get("/{dataset_id}", response_model=DatasetMetadata)
def get_dataset(dataset_id: int, request: Request) -> DatasetMetadata:
    """Retrieve metadata for a specific dataset."""
    _, loader = _get_loader(request)
    return loader.get_dataset_metadata(dataset_id)


@router.get("/{dataset_id}/columns", response_model=DatasetColumnsResponse)
def get_dataset_columns(dataset_id: int, request: Request) -> DatasetColumnsResponse:
    """Return column-level schema and summary metadata for a dataset."""
    _, loader = _get_loader(request)
    return loader.get_columns_info(dataset_id)


@router.get("/{dataset_id}/preview", response_model=DatasetPreviewResponse)
def preview_dataset(
    dataset_id: int,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
) -> DatasetPreviewResponse:
    """Return a paginated preview of rows from the specified dataset."""
    _, loader = _get_loader(request)
    return loader.get_preview(dataset_id, page=page, page_size=page_size)


@router.post("/{dataset_id}/activate", response_model=DatasetMetadata)
def activate_dataset(dataset_id: int, request: Request) -> DatasetMetadata:
    """Set the specified dataset as the active workspace dataset."""
    repo, _ = _get_loader(request)
    updated = repo.set_active(dataset_id)
    if updated is None:
        raise DatasetNotFoundError(dataset_id)
    return DatasetMetadata(**updated)
