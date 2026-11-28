"""Non-destructive data cleaning engine with configurable strategies and audit trail."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd

from app.config import Settings
from app.db.repository import CleaningRepository, DatasetRepository, ValidationRepository
from app.schemas.cleaning import (
    BeforeAfterComparison,
    CleaningAction,
    CleaningHistoryItem,
    CleaningHistoryResponse,
    CleaningOptions,
    CleaningRunResponse,
)
from app.schemas.dataset import DatasetMetadata
from app.schemas.validation import DatasetQualitySummary
from app.services.dataset_loader import (
    DatasetError,
    DatasetLoaderService,
    compute_sha256,
    extract_columns_metadata,
    inspect_telco_schema,
    sanitize_filename,
)
from app.services.validation_engine import (
    TELCO_CANONICAL_CATEGORIES,
    find_customer_id_column,
    validate_dataframe,
)


def _clean_dataframe_full(
    raw_df: pd.DataFrame,
    options: CleaningOptions,
    *,
    is_telco_schema: bool | None = None,
):
    """Apply configurable, non-destructive cleaning transformations and return full validation artifacts."""
    before_summary, _, _ = validate_dataframe(raw_df, is_telco_schema=is_telco_schema)
    df = raw_df.copy(deep=True)
    actions: list[CleaningAction] = []
    stats = {"type_fixes_count": 0, "duplicates_removed": 0}

    # 1. Trim whitespace and normalize blank strings to NA
    if options.trim_whitespace:
        total_trimmed = 0
        total_blanks = 0
        for col in df.columns:
            if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
                non_null = df[col].notna()
                as_str = df.loc[non_null, col].astype(str)
                stripped = as_str.str.strip()
                blank_mask = stripped == ""
                trimmed_mask = (as_str != stripped) & (~blank_mask)
                total_trimmed += int(trimmed_mask.sum())
                total_blanks += int(blank_mask.sum())

                # Apply stripped values, turning empty strings into pd.NA
                cleaned_col = df[col].copy()
                cleaned_col.loc[non_null] = stripped.where(~blank_mask, other=pd.NA)
                df[col] = cleaned_col

        if total_trimmed > 0 or total_blanks > 0:
            actions.append(
                CleaningAction(
                    step="trim_whitespace_and_blanks",
                    column=None,
                    affected_rows=total_trimmed + total_blanks,
                    description=(
                        f"Trimmed whitespace on {total_trimmed} cell(s) and converted "
                        f"{total_blanks} blank/whitespace-only string(s) to missing (NA)."
                    ),
                    decision_rationale=(
                        "Whitespace-only strings hide missing data from pandas and prevent numeric parsing."
                    ),
                )
            )

    # 2. Safe numeric coercion for numeric-like string columns (e.g., TotalCharges)
    if options.coerce_numeric_columns:
        id_col = find_customer_id_column([str(c) for c in df.columns])
        for col in df.columns:
            if str(col) == id_col:
                continue
            if pd.api.types.is_numeric_dtype(df[col]) or pd.api.types.is_bool_dtype(df[col]):
                continue
            non_null = df[col].dropna()
            if non_null.empty:
                continue
            stripped = non_null.astype(str).str.strip()
            non_blank = stripped[stripped != ""]
            if non_blank.empty:
                continue
            parsed = pd.to_numeric(non_blank, errors="coerce")
            success_rate = float(parsed.notna().mean())
            if str(col) == "TotalCharges" or success_rate >= 0.8:
                coerced_series = pd.to_numeric(df[col].astype(str).str.strip().replace("", np.nan), errors="coerce")
                newly_na = int(coerced_series.isna().sum() - df[col].isna().sum())
                df[col] = coerced_series.astype("float64")
                stats["type_fixes_count"] += 1
                actions.append(
                    CleaningAction(
                        step="coerce_numeric_column",
                        column=str(col),
                        affected_rows=max(0, newly_na) if newly_na > 0 else int(len(df)),
                        description=(
                            f"Converted '{col}' from '{raw_df[col].dtype}' to 'float64'"
                            + (f" ({newly_na} unparseable/blank entry(s) set to NaN)." if newly_na > 0 else ".")
                        ),
                        decision_rationale=(
                            "Numeric billing/metric fields must use numeric dtypes for aggregations, "
                            "statistical tests, and ML scaling."
                        ),
                    )
                )

    # 3. Domain-aware handling of TotalCharges missing values
    if "TotalCharges" in df.columns and pd.api.types.is_numeric_dtype(df["TotalCharges"]):
        tc_missing_mask = df["TotalCharges"].isna()
        tc_missing_count = int(tc_missing_mask.sum())
        if tc_missing_count > 0:
            strategy = options.total_charges_missing_strategy
            if strategy == "zero_if_tenure_zero_else_median":
                zero_imputed = 0
                if "tenure" in df.columns:
                    ten_num = pd.to_numeric(df["tenure"], errors="coerce")
                    tenure_zero_mask = tc_missing_mask & (ten_num == 0)
                    zero_imputed = int(tenure_zero_mask.sum())
                    if zero_imputed > 0:
                        df.loc[tenure_zero_mask, "TotalCharges"] = 0.0

                remaining_mask = df["TotalCharges"].isna()
                remaining_count = int(remaining_mask.sum())
                median_val = float(df["TotalCharges"].median()) if df["TotalCharges"].notna().any() else 0.0
                if remaining_count > 0:
                    df.loc[remaining_mask, "TotalCharges"] = round(median_val, 2)

                actions.append(
                    CleaningAction(
                        step="handle_total_charges_missing",
                        column="TotalCharges",
                        affected_rows=tc_missing_count,
                        description=(
                            f"Imputed {zero_imputed} missing TotalCharges value(s) as 0.0 where tenure == 0"
                            + (
                                f" and {remaining_count} remaining missing value(s) with median ({median_val:.2f})."
                                if remaining_count > 0
                                else "."
                            )
                        ),
                        decision_rationale=(
                            "Customers with tenure == 0 have not completed a billing cycle; setting TotalCharges = 0.0 "
                            "preserves valid records without introducing billing bias."
                        ),
                    )
                )
            elif strategy == "median":
                median_val = float(df["TotalCharges"].median()) if df["TotalCharges"].notna().any() else 0.0
                df.loc[tc_missing_mask, "TotalCharges"] = round(median_val, 2)
                actions.append(
                    CleaningAction(
                        step="handle_total_charges_missing",
                        column="TotalCharges",
                        affected_rows=tc_missing_count,
                        description=f"Imputed {tc_missing_count} missing TotalCharges value(s) with median ({median_val:.2f}).",
                        decision_rationale="Median imputation preserves row count and resists skewness.",
                    )
                )
            elif strategy == "mean":
                mean_val = float(df["TotalCharges"].mean()) if df["TotalCharges"].notna().any() else 0.0
                df.loc[tc_missing_mask, "TotalCharges"] = round(mean_val, 2)
                actions.append(
                    CleaningAction(
                        step="handle_total_charges_missing",
                        column="TotalCharges",
                        affected_rows=tc_missing_count,
                        description=f"Imputed {tc_missing_count} missing TotalCharges value(s) with mean ({mean_val:.2f}).",
                        decision_rationale="Mean imputation applied per user configuration.",
                    )
                )
            elif strategy == "drop_rows":
                df = df.loc[~tc_missing_mask].copy()
                actions.append(
                    CleaningAction(
                        step="handle_total_charges_missing",
                        column="TotalCharges",
                        affected_rows=tc_missing_count,
                        description=f"Dropped {tc_missing_count} row(s) with missing TotalCharges.",
                        decision_rationale="Row removal requested via configuration.",
                    )
                )

    # 4. Normalize categorical values
    if options.normalize_categories:
        for col in df.columns:
            if pd.api.types.is_numeric_dtype(df[col]) or pd.api.types.is_bool_dtype(df[col]):
                continue
            col_str = str(col)
            non_null_mask = df[col].notna()
            if not non_null_mask.any():
                continue
            series_str = df.loc[non_null_mask, col].astype(str).str.strip()

            if col_str in TELCO_CANONICAL_CATEGORIES:
                canonical_map = {val.lower(): val for val in TELCO_CANONICAL_CATEGORIES[col_str]}
                mapped = series_str.map(lambda val: canonical_map.get(val.lower(), val))
                changed = int((mapped != series_str).sum())
                if changed > 0:
                    df.loc[non_null_mask, col] = mapped
                    actions.append(
                        CleaningAction(
                            step="normalize_categorical_labels",
                            column=col_str,
                            affected_rows=changed,
                            description=f"Normalized {changed} category label(s) in '{col_str}' to canonical casing.",
                            decision_rationale="Consistent category casing prevents split groups in EDA and ML encoding.",
                        )
                    )
            else:
                # Standardize mixed-case variants to most common observed variant
                lowered = series_str.str.lower()
                if lowered.nunique() < series_str.nunique():
                    most_common = (
                        series_str.groupby(lowered)
                        .agg(lambda s: s.value_counts().index[0])
                        .to_dict()
                    )
                    mapped = lowered.map(most_common)
                    changed = int((mapped != series_str).sum())
                    if changed > 0:
                        df.loc[non_null_mask, col] = mapped
                        actions.append(
                            CleaningAction(
                                step="normalize_categorical_labels",
                                column=col_str,
                                affected_rows=changed,
                                description=f"Unified {changed} mixed-case label(s) in '{col_str}'.",
                                decision_rationale="Merged case variants to prevent fragmented categories.",
                            )
                        )

        if options.simplify_service_no_labels:
            simplified_cols = (
                "MultipleLines",
                "OnlineSecurity",
                "OnlineBackup",
                "DeviceProtection",
                "TechSupport",
                "StreamingTV",
                "StreamingMovies",
            )
            for col_name in simplified_cols:
                if col_name in df.columns:
                    mask = df[col_name].isin(["No internet service", "No phone service"])
                    affected = int(mask.sum())
                    if affected > 0:
                        df.loc[mask, col_name] = "No"
                        actions.append(
                            CleaningAction(
                                step="simplify_service_labels",
                                column=col_name,
                                affected_rows=affected,
                                description=f"Simplified {affected} 'No internet/phone service' label(s) to 'No' in '{col_name}'.",
                                decision_rationale="Optional simplification of redundant service-dependency labels.",
                            )
                        )

    # 5. Drop invalid target rows (e.g., Churn not in {Yes, No})
    if options.drop_invalid_target_rows and "Churn" in df.columns:
        valid_target_mask = df["Churn"].isin(["Yes", "No"])
        invalid_target_count = int((~valid_target_mask).sum())
        if invalid_target_count > 0:
            df = df.loc[valid_target_mask].copy()
            actions.append(
                CleaningAction(
                    step="drop_invalid_target_rows",
                    column="Churn",
                    affected_rows=invalid_target_count,
                    description=f"Removed {invalid_target_count} row(s) with missing or invalid 'Churn' target label.",
                    decision_rationale="Target labels must be valid ('Yes' or 'No') for churn analytics and supervised ML.",
                )
            )

    # 6. General missing value handling for remaining numeric & categorical columns
    for col in df.columns:
        col_name = str(col)
        missing_mask = df[col].isna()
        missing_count = int(missing_mask.sum())
        if missing_count == 0:
            continue

        if pd.api.types.is_numeric_dtype(df[col]):
            if col_name == "TotalCharges" and options.total_charges_missing_strategy == "keep_na":
                continue
            num_strat = options.general_missing_numeric_strategy
            if num_strat == "median":
                fill_val = float(df[col].median()) if df[col].notna().any() else 0.0
                df.loc[missing_mask, col] = fill_val
                desc = f"Imputed {missing_count} missing numeric value(s) in '{col_name}' with median ({fill_val:.4g})."
            elif num_strat == "mean":
                fill_val = float(df[col].mean()) if df[col].notna().any() else 0.0
                df.loc[missing_mask, col] = fill_val
                desc = f"Imputed {missing_count} missing numeric value(s) in '{col_name}' with mean ({fill_val:.4g})."
            elif num_strat == "zero":
                df.loc[missing_mask, col] = 0
                desc = f"Imputed {missing_count} missing numeric value(s) in '{col_name}' with 0."
            elif num_strat == "drop_rows":
                df = df.loc[~missing_mask].copy()
                desc = f"Dropped {missing_count} row(s) with missing '{col_name}'."
            else:
                continue
            actions.append(
                CleaningAction(
                    step="impute_or_drop_missing_numeric",
                    column=col_name,
                    affected_rows=missing_count,
                    description=desc,
                    decision_rationale=f"Applied configured numeric missing-value strategy '{num_strat}'.",
                )
            )
        else:
            cat_strat = options.general_missing_categorical_strategy
            if cat_strat == "mode":
                mode_series = df[col].dropna().mode()
                fill_val = str(mode_series.iloc[0]) if not mode_series.empty else "Unknown"
                df.loc[missing_mask, col] = fill_val
                desc = f"Imputed {missing_count} missing categorical value(s) in '{col_name}' with mode ('{fill_val}')."
            elif cat_strat == "unknown_label":
                df.loc[missing_mask, col] = "Unknown"
                desc = f"Filled {missing_count} missing categorical value(s) in '{col_name}' with 'Unknown'."
            elif cat_strat == "drop_rows":
                df = df.loc[~missing_mask].copy()
                desc = f"Dropped {missing_count} row(s) with missing '{col_name}'."
            else:
                continue
            actions.append(
                CleaningAction(
                    step="impute_or_drop_missing_categorical",
                    column=col_name,
                    affected_rows=missing_count,
                    description=desc,
                    decision_rationale=f"Applied configured categorical missing-value strategy '{cat_strat}'.",
                )
            )

    # 7. Fix negative numeric values in billing/tenure columns
    if options.fix_negative_numeric_values:
        for col_name in ("tenure", "MonthlyCharges", "TotalCharges"):
            if col_name in df.columns and pd.api.types.is_numeric_dtype(df[col_name]):
                neg_mask = df[col_name] < 0
                neg_count = int(neg_mask.sum())
                if neg_count > 0:
                    df.loc[neg_mask, col_name] = 0
                    actions.append(
                        CleaningAction(
                            step="clamp_negative_values",
                            column=col_name,
                            affected_rows=neg_count,
                            description=f"Clamped {neg_count} negative value(s) in '{col_name}' to 0.",
                            decision_rationale="Tenure and billing charges cannot physically be negative.",
                        )
                    )

    # 8. Remove duplicates (exact rows first, then duplicate customer IDs)
    if options.remove_duplicate_rows:
        before_len = len(df)
        df = df.drop_duplicates(keep="first").copy()
        removed_exact = before_len - len(df)
        if removed_exact > 0:
            stats["duplicates_removed"] += removed_exact
            actions.append(
                CleaningAction(
                    step="remove_duplicate_rows",
                    column=None,
                    affected_rows=removed_exact,
                    description=f"Removed {removed_exact} exact duplicate row(s), keeping first occurrence.",
                    decision_rationale="Exact duplicate records inflate counts and introduce train/test leakage.",
                )
            )

    if options.remove_duplicate_customer_ids:
        id_col = find_customer_id_column([str(c) for c in df.columns])
        if id_col is not None:
            non_null_id = df[id_col].notna()
            dup_id_mask = non_null_id & df[id_col].astype(str).str.strip().duplicated(keep="first")
            removed_ids = int(dup_id_mask.sum())
            if removed_ids > 0:
                df = df.loc[~dup_id_mask].copy()
                stats["duplicates_removed"] += removed_ids
                actions.append(
                    CleaningAction(
                        step="remove_duplicate_customer_ids",
                        column=id_col,
                        affected_rows=removed_ids,
                        description=f"Removed {removed_ids} duplicate '{id_col}' record(s), keeping first occurrence.",
                        decision_rationale="Customer ID should uniquely identify each customer entity.",
                    )
                )

    # 9. Optional IQR outlier capping (off by default to preserve legitimate accounts)
    if options.cap_iqr_outliers:
        for col in df.columns:
            if not pd.api.types.is_numeric_dtype(df[col]) or pd.api.types.is_bool_dtype(df[col]):
                continue
            unique_vals = set(df[col].dropna().unique().tolist())
            if len(unique_vals) <= 2 and unique_vals.issubset({0, 1, 0.0, 1.0}):
                continue
            q1 = float(df[col].quantile(0.25))
            q3 = float(df[col].quantile(0.75))
            iqr = q3 - q1
            if iqr <= 0:
                continue
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            out_mask = (df[col] < lower) | (df[col] > upper)
            out_count = int(out_mask.sum())
            if out_count > 0:
                df[col] = df[col].clip(lower=lower, upper=upper)
                actions.append(
                    CleaningAction(
                        step="cap_iqr_outliers",
                        column=str(col),
                        affected_rows=out_count,
                        description=f"Winsorized {out_count} IQR outlier(s) in '{col}' to [{lower:.2f}, {upper:.2f}].",
                        decision_rationale="Outlier capping explicitly enabled via cleaning options.",
                    )
                )

    df = df.reset_index(drop=True)
    after_summary, after_issues, after_profiles = validate_dataframe(
        df, is_telco_schema=is_telco_schema
    )
    return df, actions, before_summary, after_summary, after_issues, after_profiles, stats


def clean_dataframe(
    raw_df: pd.DataFrame,
    options: CleaningOptions,
    *,
    is_telco_schema: bool | None = None,
) -> tuple[pd.DataFrame, list[CleaningAction], DatasetQualitySummary, DatasetQualitySummary, dict[str, int]]:
    """Apply configurable, non-destructive cleaning transformations to a copy of raw_df."""
    df, actions, before_summary, after_summary, _, _, stats = _clean_dataframe_full(
        raw_df,
        options,
        is_telco_schema=is_telco_schema,
    )
    return df, actions, before_summary, after_summary, stats


class CleaningService:
    """Coordinates non-destructive dataset cleaning, file persistence, and SQLite audit logging."""

    def __init__(
        self,
        settings: Settings,
        loader: DatasetLoaderService,
        dataset_repo: DatasetRepository,
        cleaning_repo: CleaningRepository,
    ) -> None:
        self.settings = settings
        self.loader = loader
        self.dataset_repo = dataset_repo
        self.cleaning_repo = cleaning_repo

    def _resolve_source_dataset(self, dataset_id: int | None) -> DatasetMetadata:
        if dataset_id is not None:
            return self.loader.get_dataset_metadata(dataset_id)
        active = self.dataset_repo.get_active()
        if active is None:
            from app.services.dataset_loader import DatasetValidationError

            raise DatasetValidationError(
                "No active dataset is registered. Upload or scan a raw dataset first.",
                error_code="NO_ACTIVE_DATASET",
            )
        return DatasetMetadata(**active)

    def run_cleaning(
        self,
        dataset_id: int | None = None,
        options: CleaningOptions | None = None,
    ) -> CleaningRunResponse:
        """Clean the target dataset non-destructively and save output into data/cleaned/."""
        resolved_options = options or CleaningOptions()
        source_meta = self._resolve_source_dataset(dataset_id)
        _, raw_df = self.loader.load_dataframe(source_meta.id)

        cleaned_df, actions, before_summary, after_summary, after_issues, after_profiles, stats = (
            _clean_dataframe_full(
                raw_df,
                resolved_options,
                is_telco_schema=source_meta.is_telco_schema,
            )
        )

        self.settings.ensure_directories()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_stem = sanitize_filename(Path(source_meta.filename).stem)
        ext = resolved_options.output_format
        output_filename = f"{safe_stem}_cleaned_{timestamp}_{uuid4().hex[:6]}.{ext}"
        output_path = (self.settings.cleaned_dir / output_filename).resolve()

        if ext == "csv":
            cleaned_df.to_csv(output_path, index=False)
        else:
            cleaned_df.to_excel(output_path, index=False, engine="openpyxl")

        sha256 = compute_sha256(output_path)
        columns_meta = extract_columns_metadata(cleaned_df)
        is_telco, missing_cols, extra_cols = inspect_telco_schema([str(c) for c in cleaned_df.columns])

        cleaned_name = (
            resolved_options.cleaned_dataset_name.strip()
            if resolved_options.cleaned_dataset_name and resolved_options.cleaned_dataset_name.strip()
            else f"{source_meta.name} (Cleaned)"
        )

        cleaned_record = self.dataset_repo.create_dataset(
            name=cleaned_name,
            filename=output_filename,
            source_type="cleaned",
            stage="cleaned",
            parent_dataset_id=source_meta.id,
            file_path=str(output_path),
            file_size_bytes=output_path.stat().st_size,
            sha256=sha256,
            row_count=int(len(cleaned_df)),
            column_count=int(len(cleaned_df.columns)),
            is_telco_schema=is_telco,
            missing_telco_columns=missing_cols,
            extra_columns=extra_cols,
            columns_metadata=[col.model_dump() for col in columns_meta],
            data_quality_score=after_summary.data_quality_score,
            activate=resolved_options.activate_cleaned_dataset,
        )

        # Persist post-cleaning validation run so Quality & Profiling tables load immediately
        ValidationRepository(self.settings.db_path).create_run(
            dataset_id=cleaned_record["id"],
            data_quality_score=after_summary.data_quality_score,
            total_issues=after_summary.total_issues,
            critical_count=after_summary.severity_counts.critical,
            high_count=after_summary.severity_counts.high,
            medium_count=after_summary.severity_counts.medium,
            low_count=after_summary.severity_counts.low,
            summary=after_summary.model_dump(),
            issues=[issue.model_dump() for issue in after_issues],
            column_profiles=[profile.model_dump() for profile in after_profiles],
        )

        # Also persist latest quality score on the source dataset if it had none yet
        if source_meta.data_quality_score is None:
            self.dataset_repo.update_quality_score(source_meta.id, before_summary.data_quality_score)

        rows_removed = max(0, before_summary.total_rows - after_summary.total_rows)
        rows_preserved_pct = (
            round((after_summary.total_rows / before_summary.total_rows) * 100.0, 2)
            if before_summary.total_rows > 0
            else 0.0
        )
        missing_resolved = max(
            0,
            before_summary.total_missing_or_blank_cells - after_summary.total_missing_or_blank_cells,
        )
        comparison = BeforeAfterComparison(
            before=before_summary,
            after=after_summary,
            rows_removed=rows_removed,
            rows_preserved_pct=rows_preserved_pct,
            quality_score_delta=round(
                after_summary.data_quality_score - before_summary.data_quality_score, 2
            ),
            missing_cells_resolved=missing_resolved,
            duplicates_removed=stats["duplicates_removed"],
            type_fixes_count=stats["type_fixes_count"],
        )

        stored_run = self.cleaning_repo.create_run(
            source_dataset_id=source_meta.id,
            cleaned_dataset_id=cleaned_record["id"],
            options=resolved_options.model_dump(),
            before_summary=before_summary.model_dump(),
            after_summary=after_summary.model_dump(),
            actions_taken=[action.model_dump() for action in actions],
        )

        return CleaningRunResponse(
            run_id=stored_run["id"],
            source_dataset_id=source_meta.id,
            cleaned_dataset=DatasetMetadata(**cleaned_record),
            options=resolved_options,
            actions_taken=actions,
            comparison=comparison,
            created_at=stored_run["created_at"],
        )

    def get_run(self, run_id: int) -> CleaningHistoryItem:
        """Fetch a single cleaning run audit record."""
        row = self.cleaning_repo.get_by_id(run_id)
        if row is None:
            raise DatasetError(
                f"Cleaning run with ID {run_id} was not found.",
                error_code="CLEANING_RUN_NOT_FOUND",
                status_code=404,
            )
        return self._to_history_item(row)

    def get_history(self, dataset_id: int | None = None, limit: int = 20) -> CleaningHistoryResponse:
        """List persisted cleaning runs."""
        rows = self.cleaning_repo.list_runs(dataset_id=dataset_id, limit=limit)
        items = [self._to_history_item(row) for row in rows]
        return CleaningHistoryResponse(runs=items, total_count=len(items))

    def export_dataset_bytes(self, dataset_id: int, export_format: str) -> tuple[bytes, str, str]:
        """Serialize a registered dataset as CSV or XLSX bytes for download."""
        metadata, df = self.loader.load_dataframe(dataset_id)
        safe_stem = sanitize_filename(Path(metadata.filename).stem)
        if export_format == "csv":
            data = df.to_csv(index=False).encode("utf-8")
            return data, f"{safe_stem}.csv", "text/csv; charset=utf-8"
        if export_format == "xlsx":
            from io import BytesIO

            buffer = BytesIO()
            df.to_excel(buffer, index=False, engine="openpyxl")
            return (
                buffer.getvalue(),
                f"{safe_stem}.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        raise DatasetError(
            f"Unsupported export format '{export_format}'. Choose 'csv' or 'xlsx'.",
            error_code="UNSUPPORTED_EXPORT_FORMAT",
            status_code=400,
        )

    @staticmethod
    def _to_history_item(row: dict) -> CleaningHistoryItem:
        return CleaningHistoryItem(
            run_id=row["id"],
            source_dataset_id=row["source_dataset_id"],
            cleaned_dataset_id=row["cleaned_dataset_id"],
            source_dataset_name=row.get("source_dataset_name"),
            cleaned_dataset_name=row.get("cleaned_dataset_name"),
            options=CleaningOptions(**row["options"]),
            before_summary=DatasetQualitySummary(**row["before_summary"]),
            after_summary=DatasetQualitySummary(**row["after_summary"]),
            actions_taken=[CleaningAction(**item) for item in row["actions_taken"]],
            created_at=row["created_at"],
        )
