"""API endpoints for Overview KPIs, Exploratory Data Analysis (EDA), and Business Insights."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request

from app.db.repository import DatasetRepository
from app.schemas.analytics import (
    BusinessInsightsResponse,
    CategoricalEdaResponse,
    ConsolidatedAnalyticsResponse,
    CorrelationEdaResponse,
    DistributionEdaResponse,
    EdaFilters,
    OverviewResponse,
    ServiceAddonEdaResponse,
)
from app.services.dataset_loader import DatasetLoaderService
from app.services.eda_engine import EdaService
from app.services.insights_engine import generate_business_insights

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Insights"])


def _get_eda_service(request: Request) -> EdaService:
    settings = request.app.state.settings
    repo = DatasetRepository(settings.db_path)
    loader = DatasetLoaderService(settings, repo)
    return EdaService(loader, repo)


def parse_eda_filters(
    contract: str | None = Query(default=None),
    internet_service: str | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    senior_citizen: int | None = Query(default=None, ge=0, le=1),
    gender: str | None = Query(default=None),
    churn: Literal["Yes", "No"] | None = Query(default=None),
    min_tenure: int | None = Query(default=None, ge=0),
    max_tenure: int | None = Query(default=None, ge=0),
    min_monthly_charges: float | None = Query(default=None, ge=0.0),
    max_monthly_charges: float | None = Query(default=None, ge=0.0),
) -> EdaFilters:
    """Parse optional interactive EDA filter query parameters."""
    return EdaFilters(
        contract=contract,
        internet_service=internet_service,
        payment_method=payment_method,
        senior_citizen=senior_citizen,
        gender=gender,
        churn=churn,
        min_tenure=min_tenure,
        max_tenure=max_tenure,
        min_monthly_charges=min_monthly_charges,
        max_monthly_charges=max_monthly_charges,
    )


@router.get("/overview", response_model=OverviewResponse)
def get_overview_kpis(
    request: Request,
    dataset_id: int | None = Query(default=None),
    require_cleaned: bool = Query(default=False),
    filters: EdaFilters = Depends(parse_eda_filters),
) -> OverviewResponse:
    """Return Overview Dashboard KPIs and top-level churn summary charts."""
    service = _get_eda_service(request)
    return service.get_overview(
        dataset_id=dataset_id,
        require_cleaned=require_cleaned,
        filters=filters,
    )


@router.get("/eda/categorical", response_model=CategoricalEdaResponse)
def get_categorical_eda(
    request: Request,
    dataset_id: int | None = Query(default=None),
    require_cleaned: bool = Query(default=False),
    filters: EdaFilters = Depends(parse_eda_filters),
) -> CategoricalEdaResponse:
    """Return churn breakdowns across contract, internet service, payment method, and demographics."""
    service = _get_eda_service(request)
    return service.get_categorical_eda(
        dataset_id=dataset_id,
        require_cleaned=require_cleaned,
        filters=filters,
    )


@router.get("/eda/distributions", response_model=DistributionEdaResponse)
def get_distribution_eda(
    request: Request,
    dataset_id: int | None = Query(default=None),
    require_cleaned: bool = Query(default=False),
    filters: EdaFilters = Depends(parse_eda_filters),
) -> DistributionEdaResponse:
    """Return tenure cohorts, histograms, and box-plot payloads for tenure, monthly, and total charges."""
    service = _get_eda_service(request)
    return service.get_distribution_eda(
        dataset_id=dataset_id,
        require_cleaned=require_cleaned,
        filters=filters,
    )


@router.get("/eda/services", response_model=ServiceAddonEdaResponse)
def get_service_eda(
    request: Request,
    dataset_id: int | None = Query(default=None),
    require_cleaned: bool = Query(default=False),
    filters: EdaFilters = Depends(parse_eda_filters),
) -> ServiceAddonEdaResponse:
    """Return churn analysis across telecom services and internet add-on bundle depth."""
    service = _get_eda_service(request)
    return service.get_service_eda(
        dataset_id=dataset_id,
        require_cleaned=require_cleaned,
        filters=filters,
    )


@router.get("/eda/correlations", response_model=CorrelationEdaResponse)
def get_correlation_eda(
    request: Request,
    dataset_id: int | None = Query(default=None),
    require_cleaned: bool = Query(default=False),
    filters: EdaFilters = Depends(parse_eda_filters),
) -> CorrelationEdaResponse:
    """Return Pearson & Spearman correlation heatmaps and Contract x Tenure segment heatmap."""
    service = _get_eda_service(request)
    return service.get_correlation_eda(
        dataset_id=dataset_id,
        require_cleaned=require_cleaned,
        filters=filters,
    )


@router.get("/insights", response_model=BusinessInsightsResponse)
def get_business_insights(
    request: Request,
    dataset_id: int | None = Query(default=None),
    require_cleaned: bool = Query(default=False),
    filters: EdaFilters = Depends(parse_eda_filters),
) -> BusinessInsightsResponse:
    """Generate automated statistical findings, high-risk segments, and actionable recommendations."""
    service = _get_eda_service(request)
    context, _, filtered_df, _ = service.load_prepared(
        dataset_id=dataset_id,
        require_cleaned=require_cleaned,
        filters=filters,
    )
    return generate_business_insights(filtered_df, context)


@router.get("/consolidated", response_model=ConsolidatedAnalyticsResponse)
def get_consolidated_analytics(
    request: Request,
    dataset_id: int | None = Query(default=None),
    require_cleaned: bool = Query(default=False),
    filters: EdaFilters = Depends(parse_eda_filters),
) -> ConsolidatedAnalyticsResponse:
    """Return a consolidated payload containing Overview KPIs, all EDA sections, and Business Insights."""
    service = _get_eda_service(request)
    context, _, filtered_df, available_filters = service.load_prepared(
        dataset_id=dataset_id,
        require_cleaned=require_cleaned,
        filters=filters,
    )
    overview = service.build_overview_from_df(context, filtered_df)
    categorical_eda = service.build_categorical_from_df(
        context, filtered_df, available_filters, filters
    )
    distribution_eda = service.build_distribution_from_df(context, filtered_df, filters)
    service_eda = service.build_service_from_df(context, filtered_df, filters)
    correlation_eda = service.build_correlation_from_df(context, filtered_df, filters)
    insights = generate_business_insights(filtered_df, context)

    return ConsolidatedAnalyticsResponse(
        overview=overview,
        categorical_eda=categorical_eda,
        distribution_eda=distribution_eda,
        service_eda=service_eda,
        correlation_eda=correlation_eda,
        insights=insights,
    )
