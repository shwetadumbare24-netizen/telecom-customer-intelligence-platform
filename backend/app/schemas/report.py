"""Pydantic schemas for PDF and Excel report generation and history."""

from typing import Literal
from pydantic import BaseModel, Field


class ReportGenerateRequest(BaseModel):
    """Payload to generate an executive PDF or Excel report."""

    report_type: Literal["pdf", "excel"]
    dataset_id: int | None = None
    model_run_id: int | None = None
    title: str | None = Field(default=None, max_length=160)
    include_customer_data_sheet: bool = True


class ReportMetadata(BaseModel):
    """Metadata for a generated and persisted report artifact."""

    id: int
    dataset_id: int
    dataset_name: str | None = None
    model_run_id: int | None = None
    report_type: Literal["pdf", "excel", "cleaned_csv", "cleaned_excel"]
    title: str
    filename: str
    file_path: str
    file_size_bytes: int
    created_at: str


class ReportHistoryResponse(BaseModel):
    """List of generated report artifacts stored in SQLite."""

    reports: list[ReportMetadata]
    total_count: int
