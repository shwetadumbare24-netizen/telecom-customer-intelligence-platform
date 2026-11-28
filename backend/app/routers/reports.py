"""API endpoints for generating, listing, and downloading PDF and Excel reports."""

from fastapi import APIRouter, Body, Query, Request
from fastapi.responses import Response

from app.db.repository import (
    DatasetRepository,
    ModelRepository,
    ReportRepository,
    ValidationRepository,
)
from app.schemas.report import (
    ReportGenerateRequest,
    ReportHistoryResponse,
    ReportMetadata,
)
from app.services.dataset_loader import DatasetLoaderService
from app.services.report_generator import ReportGeneratorService

router = APIRouter(prefix="/api/reports", tags=["Reports & Exports"])


def _get_service(request: Request) -> ReportGeneratorService:
    settings = request.app.state.settings
    dataset_repo = DatasetRepository(settings.db_path)
    validation_repo = ValidationRepository(settings.db_path)
    model_repo = ModelRepository(settings.db_path)
    report_repo = ReportRepository(settings.db_path)
    loader = DatasetLoaderService(settings, dataset_repo)
    return ReportGeneratorService(
        settings,
        loader,
        dataset_repo,
        validation_repo,
        model_repo,
        report_repo,
    )


@router.post("/generate", response_model=ReportMetadata, status_code=201)
def generate_report(
    request: Request,
    payload: ReportGenerateRequest = Body(...),
) -> ReportMetadata:
    """Generate a PDF or Excel report from live analytics, quality, insights, and ML data."""
    service = _get_service(request)
    return service.generate_report(payload)


@router.get("", response_model=ReportHistoryResponse)
def list_reports(
    request: Request,
    dataset_id: int | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
) -> ReportHistoryResponse:
    """List generated PDF and Excel report history stored in SQLite."""
    service = _get_service(request)
    return service.list_reports(dataset_id=dataset_id, limit=limit)


@router.get("/{report_id}/download")
def download_report(report_id: int, request: Request) -> Response:
    """Download a previously generated PDF or Excel report file."""
    service = _get_service(request)
    content, filename, media_type = service.get_report_file(report_id)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
