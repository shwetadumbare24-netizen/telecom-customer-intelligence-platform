"""Pydantic schemas for the Data Validation Engine and validation run history."""

from typing import Any, Literal
from pydantic import BaseModel, Field

SeverityLevel = Literal["critical", "high", "medium", "low", "info"]

IssueCategory = Literal[
    "missing_values",
    "blank_whitespace",
    "duplicates",
    "schema",
    "data_type",
    "categorical_consistency",
    "range_and_logic",
    "outliers",
]


class CategoryCount(BaseModel):
    """Frequency summary for a single categorical value."""

    value: str
    count: int
    pct: float


class ColumnProfile(BaseModel):
    """Comprehensive column-level statistical and quality profile."""

    name: str
    pandas_dtype: str
    semantic_type: Literal["numeric", "categorical", "boolean", "datetime", "identifier", "text"]
    non_null_count: int
    null_count: int
    blank_whitespace_count: int
    null_or_blank_pct: float
    unique_count: int
    sample_values: list[Any] = Field(default_factory=list)
    min_value: float | None = None
    max_value: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    q1: float | None = None
    q3: float | None = None
    iqr: float | None = None
    outlier_count: int = 0
    top_categories: list[CategoryCount] = Field(default_factory=list)


class ValidationIssue(BaseModel):
    """A concrete data quality or schema issue detected during validation."""

    issue_id: str
    category: IssueCategory
    severity: SeverityLevel
    column: str | None = None
    affected_count: int
    affected_pct: float
    title: str
    description: str
    sample_values: list[Any] = Field(default_factory=list)
    sample_row_indices: list[int] = Field(default_factory=list)
    recommendation: str


class SeverityCounts(BaseModel):
    """Count of detected issues grouped by severity."""

    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    info: int = 0


class DatasetQualitySummary(BaseModel):
    """Dataset-level quality metrics computed directly from the DataFrame."""

    total_rows: int
    total_columns: int
    duplicate_row_count: int
    duplicate_customer_id_count: int
    total_null_cells: int
    total_blank_whitespace_cells: int
    total_missing_or_blank_cells: int
    missing_cell_pct: float
    numeric_columns_count: int
    categorical_columns_count: int
    is_telco_schema: bool
    total_issues: int
    severity_counts: SeverityCounts
    data_quality_score: float


class ValidationRunRequest(BaseModel):
    """Optional request payload to validate a specific dataset (defaults to active dataset)."""

    dataset_id: int | None = None


class ValidationRunResponse(BaseModel):
    """Complete result of a Data Validation Engine execution."""

    run_id: int
    dataset_id: int
    dataset_name: str
    stage: Literal["raw", "cleaned"]
    created_at: str
    summary: DatasetQualitySummary
    issues: list[ValidationIssue]
    column_profiles: list[ColumnProfile]


class ValidationHistoryItem(BaseModel):
    """Compact summary entry for a persisted validation run."""

    run_id: int
    dataset_id: int
    dataset_name: str | None = None
    data_quality_score: float
    total_issues: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    created_at: str


class ValidationHistoryResponse(BaseModel):
    """Paginated/recent history of validation runs."""

    runs: list[ValidationHistoryItem]
    total_count: int
