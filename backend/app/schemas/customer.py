"""Pydantic schemas for Customer Search, Filtering, and Individual Risk Details."""

from typing import Any, Literal
from pydantic import BaseModel, Field

from app.schemas.ml import SinglePredictionResponse


class CustomerListItem(BaseModel):
    """Customer row summary returned in search/filter tables."""

    customer_id: str
    gender: str | None = None
    senior_citizen: int | None = None
    tenure: float | None = None
    contract: str | None = None
    internet_service: str | None = None
    payment_method: str | None = None
    monthly_charges: float | None = None
    total_charges: float | None = None
    actual_churn: str | None = None
    churn_probability_pct: float | None = None
    risk_level: Literal["Low", "Medium", "High"] | None = None


class CustomerListResponse(BaseModel):
    """Paginated customer directory with optional ML risk scoring."""

    dataset_id: int
    dataset_name: str
    model_run_id: int | None = None
    model_available: bool
    page: int
    page_size: int
    total_matching: int
    total_pages: int
    customers: list[CustomerListItem]


class CustomerCohortComparison(BaseModel):
    """Compares an individual customer against overall dataset averages."""

    customer_tenure: float | None = None
    dataset_avg_tenure: float | None = None
    customer_monthly_charges: float | None = None
    dataset_avg_monthly_charges: float | None = None
    customer_total_charges: float | None = None
    dataset_avg_total_charges: float | None = None


class CustomerDetailResponse(BaseModel):
    """Complete individual customer profile, cohort comparison, and live ML churn prediction."""

    dataset_id: int
    dataset_name: str
    customer_id: str
    profile: dict[str, Any]
    cohort_comparison: CustomerCohortComparison
    prediction: SinglePredictionResponse | None = None
    prediction_notice: str | None = None
