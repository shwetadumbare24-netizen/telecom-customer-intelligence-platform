"""API endpoints for Customer Search, Filtering, and Individual Risk Details."""

from fastapi import APIRouter, Query, Request

from app.db.repository import DatasetRepository, ModelRepository
from app.schemas.customer import CustomerDetailResponse, CustomerListResponse
from app.services.customer_service import CustomerService
from app.services.dataset_loader import DatasetLoaderService
from app.services.ml_engine import MlService

router = APIRouter(prefix="/api/customers", tags=["Customer Analysis"])


def _get_service(request: Request) -> CustomerService:
    settings = request.app.state.settings
    dataset_repo = DatasetRepository(settings.db_path)
    model_repo = ModelRepository(settings.db_path)
    loader = DatasetLoaderService(settings, dataset_repo)
    ml_service = MlService(settings, loader, dataset_repo, model_repo)
    return CustomerService(loader, dataset_repo, model_repo, ml_service)


@router.get("", response_model=CustomerListResponse)
def list_customers(
    request: Request,
    dataset_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    contract: str | None = Query(default=None),
    internet_service: str | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    churn: str | None = Query(default=None),
    risk_level: str | None = Query(default=None, pattern="^(Low|Medium|High)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> CustomerListResponse:
    """Search and filter customers with live ML churn risk scores when a model is active."""
    service = _get_service(request)
    return service.list_customers(
        dataset_id=dataset_id,
        search=search,
        contract=contract,
        internet_service=internet_service,
        payment_method=payment_method,
        churn=churn,
        risk_level=risk_level,
        page=page,
        page_size=page_size,
    )


@router.get("/{customer_id}", response_model=CustomerDetailResponse)
def get_customer_detail(
    customer_id: str,
    request: Request,
    dataset_id: int | None = Query(default=None),
    model_run_id: int | None = Query(default=None),
) -> CustomerDetailResponse:
    """Retrieve a single customer's profile, dataset comparison, and live ML churn risk prediction."""
    service = _get_service(request)
    return service.get_customer_detail(
        customer_id,
        dataset_id=dataset_id,
        model_run_id=model_run_id,
    )
