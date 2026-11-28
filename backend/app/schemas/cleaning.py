"""Pydantic schemas for Non-Destructive Data Cleaning and run history."""

from typing import Literal
from pydantic import BaseModel, Field

from app.schemas.dataset import DatasetMetadata
from app.schemas.validation import DatasetQualitySummary


class CleaningOptions(BaseModel):
    """Configurable options controlling non-destructive dataset cleaning."""

    trim_whitespace: bool = True
    coerce_numeric_columns: bool = True
    total_charges_missing_strategy: Literal[
        "zero_if_tenure_zero_else_median",
        "median",
        "mean",
        "drop_rows",
        "keep_na",
    ] = "zero_if_tenure_zero_else_median"
    general_missing_numeric_strategy: Literal["median", "mean", "zero", "drop_rows", "leave"] = "median"
    general_missing_categorical_strategy: Literal["mode", "unknown_label", "drop_rows", "leave"] = "mode"
    remove_duplicate_rows: bool = True
    remove_duplicate_customer_ids: bool = True
    normalize_categories: bool = True
    simplify_service_no_labels: bool = False
    drop_invalid_target_rows: bool = True
    fix_negative_numeric_values: bool = True
    cap_iqr_outliers: bool = False
    output_format: Literal["csv", "xlsx"] = "csv"
    activate_cleaned_dataset: bool = True
    cleaned_dataset_name: str | None = None


class CleaningRunRequest(BaseModel):
    """Request payload to clean a specific dataset (defaults to active dataset)."""

    dataset_id: int | None = None
    options: CleaningOptions = Field(default_factory=CleaningOptions)


class CleaningAction(BaseModel):
    """Audit entry documenting a single transformation applied during cleaning."""

    step: str
    column: str | None = None
    affected_rows: int
    description: str
    decision_rationale: str


class BeforeAfterComparison(BaseModel):
    """Quantitative comparison between the source dataset and cleaned output."""

    before: DatasetQualitySummary
    after: DatasetQualitySummary
    rows_removed: int
    rows_preserved_pct: float
    quality_score_delta: float
    missing_cells_resolved: int
    duplicates_removed: int
    type_fixes_count: int


class CleaningRunResponse(BaseModel):
    """Structured result returned after executing non-destructive cleaning."""

    run_id: int
    source_dataset_id: int
    cleaned_dataset: DatasetMetadata
    options: CleaningOptions
    actions_taken: list[CleaningAction]
    comparison: BeforeAfterComparison
    created_at: str


class CleaningHistoryItem(BaseModel):
    """Compact summary entry for a persisted cleaning run."""

    run_id: int
    source_dataset_id: int
    cleaned_dataset_id: int | None = None
    source_dataset_name: str | None = None
    cleaned_dataset_name: str | None = None
    options: CleaningOptions
    before_summary: DatasetQualitySummary
    after_summary: DatasetQualitySummary
    actions_taken: list[CleaningAction]
    created_at: str


class CleaningHistoryResponse(BaseModel):
    """History of non-destructive cleaning runs."""

    runs: list[CleaningHistoryItem]
    total_count: int
