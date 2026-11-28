"""Pydantic schemas for dataset loading, profiling, preview, and health endpoints."""

from typing import Any, Literal
from pydantic import BaseModel, Field


class ColumnInfo(BaseModel):
    """Schema and lightweight summary statistics for a single dataset column."""

    name: str
    pandas_dtype: str
    inferred_type: Literal["numeric", "categorical", "boolean", "datetime", "identifier", "text"]
    non_null_count: int
    null_count: int
    null_pct: float
    unique_count: int
    sample_values: list[Any] = Field(default_factory=list)


class DatasetMetadata(BaseModel):
    """Registered dataset metadata stored in SQLite."""

    id: int
    name: str
    filename: str
    source_type: Literal["default_raw", "uploaded", "cleaned"]
    stage: Literal["raw", "cleaned"]
    parent_dataset_id: int | None = None
    file_path: str
    file_size_bytes: int
    sha256: str
    row_count: int
    column_count: int
    is_telco_schema: bool
    missing_telco_columns: list[str] = Field(default_factory=list)
    extra_columns: list[str] = Field(default_factory=list)
    columns_metadata: list[ColumnInfo] = Field(default_factory=list)
    data_quality_score: float | None = None
    is_active: bool
    created_at: str


class DatasetListResponse(BaseModel):
    """List of datasets and the currently active dataset ID."""

    datasets: list[DatasetMetadata]
    active_dataset_id: int | None = None
    total_count: int


class DatasetUploadResponse(BaseModel):
    """Response returned after a dataset upload or raw scan."""

    dataset: DatasetMetadata
    message: str
    warnings: list[str] = Field(default_factory=list)


class DatasetColumnsResponse(BaseModel):
    """Detailed column schema information for a dataset."""

    dataset_id: int
    dataset_name: str
    row_count: int
    column_count: int
    is_telco_schema: bool
    missing_telco_columns: list[str]
    columns: list[ColumnInfo]


class DatasetPreviewResponse(BaseModel):
    """Paginated preview of dataset rows."""

    dataset: DatasetMetadata
    page: int
    page_size: int
    total_rows: int
    total_pages: int
    columns: list[str]
    rows: list[dict[str, Any]]


class DefaultDatasetStatusResponse(BaseModel):
    """Availability status of the manually provided IBM Telco dataset in data/raw/."""

    available: bool
    dataset: DatasetMetadata | None = None
    expected_directory: str
    expected_filenames: list[str]
    message: str


class HealthResponse(BaseModel):
    """API and storage health summary."""

    status: Literal["ok"]
    app_name: str
    version: str
    database_connected: bool
    tables: list[str]
    dataset_count: int
    active_dataset_id: int | None = None
    raw_dataset_available: bool
