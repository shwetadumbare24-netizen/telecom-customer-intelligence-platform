"""Dataset loading, validation, registration, and preview services."""

import hashlib
import math
from pathlib import Path
import re
from typing import Any
from uuid import uuid4

from fastapi import UploadFile
import numpy as np
import pandas as pd

from app.config import DEFAULT_RAW_CANDIDATES, EXPECTED_TELCO_COLUMNS, Settings
from app.db.repository import DatasetRepository
from app.schemas.dataset import (
    ColumnInfo,
    DatasetColumnsResponse,
    DatasetMetadata,
    DatasetPreviewResponse,
    DatasetUploadResponse,
    DefaultDatasetStatusResponse,
)


class DatasetError(Exception):
    """Base exception for dataset operations."""

    def __init__(self, message: str, error_code: str = "DATASET_ERROR", status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code


class DatasetNotFoundError(DatasetError):
    """Raised when a dataset ID does not exist in SQLite."""

    def __init__(self, dataset_id: int) -> None:
        super().__init__(
            message=f"Dataset with ID {dataset_id} was not found.",
            error_code="DATASET_NOT_FOUND",
            status_code=404,
        )


class DatasetFileMissingError(DatasetError):
    """Raised when the dataset metadata exists but the backing file is missing on disk."""

    def __init__(self, file_path: str) -> None:
        super().__init__(
            message=f"Dataset file could not be found at '{file_path}'.",
            error_code="DATASET_FILE_MISSING",
            status_code=404,
        )


class DatasetValidationError(DatasetError):
    """Raised when an uploaded or raw dataset fails structural or file validation."""

    def __init__(self, message: str, error_code: str = "DATASET_VALIDATION_ERROR") -> None:
        super().__init__(message=message, error_code=error_code, status_code=400)


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file using buffered reads."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitize_filename(filename: str) -> str:
    """Sanitize a user-provided filename to safe ASCII characters."""
    base_name = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base_name).strip("._")
    return cleaned or "dataset.csv"


def to_json_safe(value: Any) -> Any:
    """Convert Pandas/NumPy scalar values into JSON-serializable Python values."""
    if value is None:
        return None
    if isinstance(value, (np.generic,)):
        value = value.item()
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def read_tabular_file(file_path: Path) -> pd.DataFrame:
    """Load a CSV or Excel file into a DataFrame without altering raw cell values."""
    if not file_path.exists() or not file_path.is_file():
        raise DatasetFileMissingError(str(file_path))

    suffix = file_path.suffix.lower()
    try:
        if suffix == ".csv":
            try:
                df = pd.read_csv(file_path, encoding="utf-8-sig")
            except UnicodeDecodeError:
                df = pd.read_csv(file_path, encoding="latin-1")
        elif suffix in (".xlsx", ".xls"):
            engine = "openpyxl" if suffix == ".xlsx" else "xlrd"
            df = pd.read_excel(file_path, engine=engine)
        else:
            raise DatasetValidationError(
                f"Unsupported file extension '{suffix}'. Allowed extensions: .csv, .xlsx, .xls.",
                error_code="UNSUPPORTED_FILE_TYPE",
            )
    except DatasetError:
        raise
    except pd.errors.EmptyDataError as exc:
        raise DatasetValidationError(
            "The dataset file is empty and contains no columns or rows.",
            error_code="EMPTY_DATASET",
        ) from exc
    except pd.errors.ParserError as exc:
        raise DatasetValidationError(
            f"Failed to parse CSV structure: {exc}",
            error_code="MALFORMED_FILE",
        ) from exc
    except Exception as exc:
        raise DatasetValidationError(
            f"Could not read dataset file '{file_path.name}': {exc}",
            error_code="FILE_READ_ERROR",
        ) from exc

    if df.columns.empty or len(df.columns) == 0:
        raise DatasetValidationError(
            "The dataset contains zero columns.",
            error_code="NO_COLUMNS",
        )
    if len(df) == 0:
        raise DatasetValidationError(
            "The dataset contains column headers but zero data rows.",
            error_code="ZERO_ROWS",
        )

    return df


def infer_column_kind(series: pd.Series, column_name: str, total_rows: int) -> str:
    """Infer a semantic column type for profiling and UI display."""
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_numeric_dtype(series):
        return "numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"

    non_null = series.dropna()
    unique_count = int(non_null.nunique(dropna=True))
    normalized_name = column_name.strip().lower()
    if normalized_name in {"customerid", "customer_id", "id"}:
        return "identifier"
    if total_rows > 0 and unique_count > 20 and (unique_count / total_rows) > 0.9:
        return "identifier"
    if unique_count <= 25 or (total_rows > 0 and (unique_count / total_rows) <= 0.1):
        return "categorical"
    return "text"


def extract_columns_metadata(df: pd.DataFrame) -> list[ColumnInfo]:
    """Build column-level metadata from an actual DataFrame."""
    total_rows = len(df)
    columns: list[ColumnInfo] = []

    for col_name in df.columns:
        series = df[col_name]
        non_null_series = series.dropna()
        non_null_count = int(non_null_series.shape[0])
        null_count = int(total_rows - non_null_count)
        null_pct = round((null_count / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
        unique_count = int(non_null_series.nunique(dropna=True))
        samples = [to_json_safe(v) for v in non_null_series.head(5).tolist()]

        columns.append(
            ColumnInfo(
                name=str(col_name),
                pandas_dtype=str(series.dtype),
                inferred_type=infer_column_kind(series, str(col_name), total_rows),
                non_null_count=non_null_count,
                null_count=null_count,
                null_pct=null_pct,
                unique_count=unique_count,
                sample_values=samples,
            )
        )

    return columns


def inspect_telco_schema(columns: list[str]) -> tuple[bool, list[str], list[str]]:
    """Compare dataset columns against the 21-column IBM Telco Customer Churn schema."""
    col_set = set(columns)
    missing = [col for col in EXPECTED_TELCO_COLUMNS if col not in col_set]
    extra = [col for col in columns if col not in EXPECTED_TELCO_COLUMNS]
    return len(missing) == 0, missing, extra


class DatasetLoaderService:
    """Coordinates dataset ingestion, raw discovery, metadata persistence, and previews."""

    def __init__(self, settings: Settings, repository: DatasetRepository) -> None:
        self.settings = settings
        self.repository = repository

    def _find_raw_candidate(self) -> Path | None:
        """Locate the raw IBM Telco CSV (or another tabular file) inside data/raw/."""
        if not self.settings.raw_dir.exists():
            return None

        for candidate_name in DEFAULT_RAW_CANDIDATES:
            candidate = self.settings.raw_dir / candidate_name
            if candidate.exists() and candidate.is_file():
                return candidate

        fallback_files = sorted(
            path
            for path in self.settings.raw_dir.iterdir()
            if path.is_file() and path.suffix.lower() in self.settings.allowed_extensions
        )
        return fallback_files[0] if fallback_files else None

    def scan_and_register_raw(self, activate_if_none: bool = True) -> DatasetMetadata | None:
        """Register the raw dataset from data/raw/ if present and not yet indexed."""
        raw_file = self._find_raw_candidate()
        if raw_file is None:
            return None

        sha256 = compute_sha256(raw_file)
        existing = self.repository.get_by_sha256_and_source(sha256, "default_raw", "raw")
        if existing and Path(existing["file_path"]).exists():
            if activate_if_none and self.repository.get_active() is None:
                existing = self.repository.set_active(existing["id"]) or existing
            return DatasetMetadata(**existing)

        df = read_tabular_file(raw_file)
        columns_meta = extract_columns_metadata(df)
        is_telco, missing_cols, extra_cols = inspect_telco_schema([str(c) for c in df.columns])
        should_activate = activate_if_none and (self.repository.get_active() is None)

        record = self.repository.create_dataset(
            name=raw_file.stem,
            filename=raw_file.name,
            source_type="default_raw",
            stage="raw",
            file_path=str(raw_file.resolve()),
            file_size_bytes=raw_file.stat().st_size,
            sha256=sha256,
            row_count=int(len(df)),
            column_count=int(len(df.columns)),
            is_telco_schema=is_telco,
            missing_telco_columns=missing_cols,
            extra_columns=extra_cols,
            columns_metadata=[col.model_dump() for col in columns_meta],
            activate=should_activate,
        )
        return DatasetMetadata(**record)

    def get_default_status(self) -> DefaultDatasetStatusResponse:
        """Return availability status for the manual raw IBM Telco dataset."""
        dataset = self.scan_and_register_raw(activate_if_none=True)
        if dataset is not None:
            return DefaultDatasetStatusResponse(
                available=True,
                dataset=dataset,
                expected_directory=str(self.settings.raw_dir),
                expected_filenames=list(DEFAULT_RAW_CANDIDATES),
                message=f"Raw dataset '{dataset.filename}' loaded ({dataset.row_count} rows, {dataset.column_count} columns).",
            )

        return DefaultDatasetStatusResponse(
            available=False,
            dataset=None,
            expected_directory=str(self.settings.raw_dir),
            expected_filenames=list(DEFAULT_RAW_CANDIDATES),
            message=(
                "No raw dataset found in backend/data/raw/. "
                "Place 'WA_Fn-UseC_-Telco-Customer-Churn.csv' in that directory and run POST /api/datasets/scan-raw, "
                "or upload a CSV/Excel file via POST /api/datasets/upload."
            ),
        )

    async def ingest_upload(
        self,
        upload_file: UploadFile,
        *,
        dataset_name: str | None = None,
        activate: bool = True,
    ) -> DatasetUploadResponse:
        """Validate and persist an uploaded CSV or Excel dataset."""
        if not upload_file.filename:
            raise DatasetValidationError("Uploaded file must have a valid filename.", "MISSING_FILENAME")

        original_name = Path(upload_file.filename).name
        suffix = Path(original_name).suffix.lower()
        if suffix not in self.settings.allowed_extensions:
            raise DatasetValidationError(
                f"Unsupported file format '{suffix}'. Allowed formats: {', '.join(self.settings.allowed_extensions)}.",
                error_code="UNSUPPORTED_FILE_TYPE",
            )

        content = await upload_file.read()
        if len(content) == 0:
            raise DatasetValidationError("Uploaded file is empty (0 bytes).", "EMPTY_FILE")
        if len(content) > self.settings.max_upload_bytes:
            raise DatasetValidationError(
                f"File exceeds maximum allowed size of {self.settings.max_upload_size_mb} MB.",
                error_code="FILE_TOO_LARGE",
            )

        self.settings.ensure_directories()
        safe_name = sanitize_filename(original_name)
        stored_filename = f"{uuid4().hex[:10]}_{safe_name}"
        destination = (self.settings.uploads_dir / stored_filename).resolve()

        try:
            destination.write_bytes(content)
            df = read_tabular_file(destination)
        except Exception:
            if destination.exists():
                destination.unlink()
            raise

        sha256 = compute_sha256(destination)
        columns_meta = extract_columns_metadata(df)
        col_names = [str(c) for c in df.columns]
        is_telco, missing_cols, extra_cols = inspect_telco_schema(col_names)

        warnings: list[str] = []
        if not is_telco:
            warnings.append(
                f"Dataset does not match full 21-column IBM Telco schema. Missing columns: {', '.join(missing_cols)}."
            )
        if extra_cols:
            warnings.append(f"Additional non-standard columns detected: {', '.join(extra_cols)}.")

        resolved_name = (dataset_name or Path(original_name).stem).strip() or Path(original_name).stem
        record = self.repository.create_dataset(
            name=resolved_name,
            filename=original_name,
            source_type="uploaded",
            stage="raw",
            file_path=str(destination),
            file_size_bytes=len(content),
            sha256=sha256,
            row_count=int(len(df)),
            column_count=int(len(df.columns)),
            is_telco_schema=is_telco,
            missing_telco_columns=missing_cols,
            extra_columns=extra_cols,
            columns_metadata=[col.model_dump() for col in columns_meta],
            activate=activate,
        )

        return DatasetUploadResponse(
            dataset=DatasetMetadata(**record),
            message=f"Dataset '{original_name}' uploaded and validated successfully.",
            warnings=warnings,
        )

    def get_dataset_metadata(self, dataset_id: int) -> DatasetMetadata:
        """Retrieve registered dataset metadata or raise DatasetNotFoundError."""
        record = self.repository.get_by_id(dataset_id)
        if record is None:
            raise DatasetNotFoundError(dataset_id)
        return DatasetMetadata(**record)

    def load_dataframe(self, dataset_id: int) -> tuple[DatasetMetadata, pd.DataFrame]:
        """Load the DataFrame backing a registered dataset."""
        metadata = self.get_dataset_metadata(dataset_id)
        df = read_tabular_file(Path(metadata.file_path))
        return metadata, df

    def get_columns_info(self, dataset_id: int) -> DatasetColumnsResponse:
        """Return detailed column information for a registered dataset."""
        metadata = self.get_dataset_metadata(dataset_id)
        return DatasetColumnsResponse(
            dataset_id=metadata.id,
            dataset_name=metadata.name,
            row_count=metadata.row_count,
            column_count=metadata.column_count,
            is_telco_schema=metadata.is_telco_schema,
            missing_telco_columns=metadata.missing_telco_columns,
            columns=metadata.columns_metadata,
        )

    def get_preview(self, dataset_id: int, page: int = 1, page_size: int = 25) -> DatasetPreviewResponse:
        """Return a paginated JSON-safe preview of dataset rows."""
        metadata, df = self.load_dataframe(dataset_id)
        total_rows = int(len(df))
        total_pages = max(1, math.ceil(total_rows / page_size))
        safe_page = min(max(1, page), total_pages)

        start = (safe_page - 1) * page_size
        end = start + page_size
        slice_df = df.iloc[start:end]

        rows = [
            {str(col): to_json_safe(val) for col, val in row.items()}
            for row in slice_df.to_dict(orient="records")
        ]

        return DatasetPreviewResponse(
            dataset=metadata,
            page=safe_page,
            page_size=page_size,
            total_rows=total_rows,
            total_pages=total_pages,
            columns=[str(c) for c in df.columns],
            rows=rows,
        )
