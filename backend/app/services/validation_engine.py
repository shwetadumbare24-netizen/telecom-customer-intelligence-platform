"""Modular Data Validation Engine for profiling, anomaly detection, and quality scoring."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from app.config import EXPECTED_TELCO_COLUMNS
from app.db.repository import DatasetRepository, ValidationRepository
from app.schemas.validation import (
    CategoryCount,
    ColumnProfile,
    DatasetQualitySummary,
    IssueCategory,
    SeverityCounts,
    SeverityLevel,
    ValidationHistoryItem,
    ValidationHistoryResponse,
    ValidationIssue,
    ValidationRunResponse,
)
from app.services.dataset_loader import (
    DatasetLoaderService,
    DatasetMetadata,
    infer_column_kind,
    inspect_telco_schema,
    to_json_safe,
)

TELCO_CANONICAL_CATEGORIES: dict[str, set[str]] = {
    "gender": {"Male", "Female"},
    "Partner": {"Yes", "No"},
    "Dependents": {"Yes", "No"},
    "PhoneService": {"Yes", "No"},
    "MultipleLines": {"Yes", "No", "No phone service"},
    "InternetService": {"DSL", "Fiber optic", "No"},
    "OnlineSecurity": {"Yes", "No", "No internet service"},
    "OnlineBackup": {"Yes", "No", "No internet service"},
    "DeviceProtection": {"Yes", "No", "No internet service"},
    "TechSupport": {"Yes", "No", "No internet service"},
    "StreamingTV": {"Yes", "No", "No internet service"},
    "StreamingMovies": {"Yes", "No", "No internet service"},
    "Contract": {"Month-to-month", "One year", "Two year"},
    "PaperlessBilling": {"Yes", "No"},
    "PaymentMethod": {
        "Electronic check",
        "Mailed check",
        "Bank transfer (automatic)",
        "Credit card (automatic)",
    },
    "Churn": {"Yes", "No"},
}

INTERNET_ADDON_COLUMNS: tuple[str, ...] = (
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
)


def find_customer_id_column(columns: list[str]) -> str | None:
    """Locate a customer identifier column using standard naming conventions."""
    lookup = {col.strip().lower(): col for col in columns}
    for candidate in ("customerid", "customer_id", "id"):
        if candidate in lookup:
            return lookup[candidate]
    return None


def _is_binary_indicator(series: pd.Series) -> bool:
    """Return True if a numeric series only takes binary values (e.g. 0 and 1)."""
    unique_vals = set(series.dropna().unique().tolist())
    return len(unique_vals) <= 2 and unique_vals.issubset({0, 1, 0.0, 1.0})


def _safe_float(value: Any) -> float | None:
    """Convert numeric scalar to finite float or None."""
    if value is None:
        return None
    converted = to_json_safe(value)
    if converted is None or isinstance(converted, bool):
        return None
    try:
        num = float(converted)
        return None if (math.isnan(num) or math.isinf(num)) else round(num, 4)
    except (TypeError, ValueError):
        return None


def _compute_iqr_stats(series: pd.Series) -> dict[str, Any]:
    """Compute quantiles, IQR, and outlier mask for a numeric series."""
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return {
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "std": None,
            "q1": None,
            "q3": None,
            "iqr": None,
            "outlier_count": 0,
            "outlier_indices": [],
            "outlier_samples": [],
        }

    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1

    if _is_binary_indicator(clean) or iqr == 0.0:
        outlier_indices: list[int] = []
        outlier_samples: list[Any] = []
    else:
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        mask = (clean < lower) | (clean > upper)
        outliers = clean[mask]
        outlier_indices = [int(idx) for idx in outliers.index[:10].tolist()]
        outlier_samples = [to_json_safe(v) for v in outliers.head(5).tolist()]

    return {
        "min": _safe_float(clean.min()),
        "max": _safe_float(clean.max()),
        "mean": _safe_float(clean.mean()),
        "median": _safe_float(clean.median()),
        "std": _safe_float(clean.std(ddof=1)) if len(clean) > 1 else 0.0,
        "q1": _safe_float(q1),
        "q3": _safe_float(q3),
        "iqr": _safe_float(iqr),
        "outlier_count": len(outlier_indices) if not _is_binary_indicator(clean) and iqr > 0 else 0,
        "outlier_indices": outlier_indices,
        "outlier_samples": outlier_samples,
        "total_outliers": int(((clean < (q1 - 1.5 * iqr)) | (clean > (q3 + 1.5 * iqr))).sum())
        if (not _is_binary_indicator(clean) and iqr > 0)
        else 0,
    }


def _compute_quality_score(
    *,
    total_rows: int,
    missing_cell_pct: float,
    duplicate_row_count: int,
    duplicate_id_count: int,
    issues: list[ValidationIssue],
) -> float:
    """Compute a deterministic 0-100 data quality score from observed anomalies."""
    if total_rows <= 0:
        return 0.0

    completeness_penalty = min(25.0, missing_cell_pct * 2.5)
    dup_pct = ((duplicate_row_count + duplicate_id_count) / total_rows) * 100.0
    uniqueness_penalty = min(25.0, dup_pct * 1.5)

    severity_weights = {"critical": 12.0, "high": 6.0, "medium": 2.5, "low": 0.75, "info": 0.0}
    severity_caps = {"critical": 36.0, "high": 24.0, "medium": 15.0, "low": 6.0, "info": 0.0}
    severity_totals: dict[str, float] = {k: 0.0 for k in severity_weights}

    for issue in issues:
        # Avoid double-penalizing duplicates already accounted for in uniqueness_penalty
        if issue.category == "duplicates":
            continue
        severity_totals[issue.severity] += severity_weights[issue.severity]

    issue_penalty = sum(
        min(severity_caps[sev], total) for sev, total in severity_totals.items()
    )

    score = max(0.0, min(100.0, 100.0 - completeness_penalty - uniqueness_penalty - issue_penalty))
    return round(score, 2)


def validate_dataframe(
    df: pd.DataFrame,
    *,
    is_telco_schema: bool | None = None,
) -> tuple[DatasetQualitySummary, list[ValidationIssue], list[ColumnProfile]]:
    """Run all validation checks and column profiling against an in-memory DataFrame."""
    total_rows = int(len(df))
    total_columns = int(len(df.columns))
    col_names = [str(c) for c in df.columns]

    detected_telco, missing_telco, extra_cols = inspect_telco_schema(col_names)
    resolved_is_telco = detected_telco if is_telco_schema is None else is_telco_schema
    telco_overlap = len(set(col_names) & set(EXPECTED_TELCO_COLUMNS))

    issues: list[ValidationIssue] = []
    issue_seq = 0

    def add_issue(
        *,
        category: IssueCategory,
        severity: SeverityLevel,
        column: str | None,
        affected_count: int,
        title: str,
        description: str,
        recommendation: str,
        sample_values: list[Any] | None = None,
        sample_row_indices: list[int] | None = None,
    ) -> None:
        nonlocal issue_seq
        issue_seq += 1
        pct = round((affected_count / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
        issues.append(
            ValidationIssue(
                issue_id=f"VAL-{issue_seq:03d}",
                category=category,
                severity=severity,
                column=column,
                affected_count=int(affected_count),
                affected_pct=pct,
                title=title,
                description=description,
                sample_values=sample_values or [],
                sample_row_indices=sample_row_indices or [],
                recommendation=recommendation,
            )
        )

    # 1. Schema checks
    if telco_overlap >= 5 and missing_telco:
        add_issue(
            category="schema",
            severity="high",
            column=None,
            affected_count=len(missing_telco),
            title="Missing expected Telco schema columns",
            description=(
                f"Dataset matches {telco_overlap} Telco columns but is missing "
                f"{len(missing_telco)} expected column(s): {', '.join(missing_telco)}."
            ),
            sample_values=missing_telco[:10],
            recommendation="Verify source export headers or upload the complete 21-column Telco schema.",
        )
    elif telco_overlap < 5:
        add_issue(
            category="schema",
            severity="info",
            column=None,
            affected_count=total_columns,
            title="Custom non-Telco dataset schema detected",
            description=(
                "Dataset does not follow the 21-column IBM Telco schema; "
                "generic validation and profiling checks were applied."
            ),
            sample_values=col_names[:10],
            recommendation="Ensure your target column and feature columns are verified before modeling.",
        )

    if telco_overlap >= 5 and extra_cols:
        add_issue(
            category="schema",
            severity="low",
            column=None,
            affected_count=len(extra_cols),
            title="Additional non-standard columns present",
            description=f"Found {len(extra_cols)} column(s) outside the standard Telco schema: {', '.join(extra_cols)}.",
            sample_values=extra_cols[:10],
            recommendation="Confirm extra columns do not introduce target leakage before training ML models.",
        )

    # 2. Duplicate checks
    dup_row_mask = df.duplicated(keep="first")
    duplicate_row_count = int(dup_row_mask.sum())
    if duplicate_row_count > 0:
        dup_indices = [int(i) for i in df.index[dup_row_mask][:10].tolist()]
        add_issue(
            category="duplicates",
            severity="high",
            column=None,
            affected_count=duplicate_row_count,
            title="Exact duplicate rows detected",
            description=f"Found {duplicate_row_count} exact duplicate row(s) across all columns.",
            sample_row_indices=dup_indices,
            recommendation="Remove exact duplicate rows during cleaning to avoid skewing metrics and ML splits.",
        )

    id_col = find_customer_id_column(col_names)
    duplicate_customer_id_count = 0
    if id_col is not None:
        id_series = df[id_col]
        non_null_ids = id_series.dropna().astype(str).str.strip()
        non_blank_ids = non_null_ids[non_null_ids != ""]
        dup_id_mask = non_blank_ids.duplicated(keep="first")
        duplicate_customer_id_count = int(dup_id_mask.sum())
        if duplicate_customer_id_count > 0:
            dup_id_values = non_blank_ids[dup_id_mask].head(5).tolist()
            dup_id_indices = [int(i) for i in non_blank_ids[dup_id_mask].index[:10].tolist()]
            add_issue(
                category="duplicates",
                severity="critical",
                column=id_col,
                affected_count=duplicate_customer_id_count,
                title=f"Duplicate customer identifiers in '{id_col}'",
                description=f"Detected {duplicate_customer_id_count} duplicate ID(s) in '{id_col}'.",
                sample_values=dup_id_values,
                sample_row_indices=dup_id_indices,
                recommendation=f"Deduplicate records by '{id_col}' (keeping first valid record) before analysis.",
            )

    # 3. Column profiling, missing/blank values, dtype inference, categories & IQR outliers
    column_profiles: list[ColumnProfile] = []
    total_null_cells = 0
    total_blank_cells = 0
    numeric_columns_count = 0
    categorical_columns_count = 0

    for col_name in col_names:
        series = df[col_name]
        null_mask = series.isna()
        null_count = int(null_mask.sum())
        total_null_cells += null_count

        is_numeric_dtype = bool(pd.api.types.is_numeric_dtype(series))
        is_bool_dtype = bool(pd.api.types.is_bool_dtype(series))

        blank_count = 0
        blank_indices: list[int] = []
        if not is_numeric_dtype and not is_bool_dtype:
            non_null_str = series[~null_mask].astype(str)
            blank_mask = non_null_str.str.strip() == ""
            blank_count = int(blank_mask.sum())
            if blank_count > 0:
                blank_indices = [int(i) for i in non_null_str.index[blank_mask][:10].tolist()]
        total_blank_cells += blank_count

        non_null_series = series.dropna()
        non_null_count = int(len(non_null_series))
        null_or_blank_pct = round(((null_count + blank_count) / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
        unique_count = int(non_null_series.nunique(dropna=True))
        samples = [to_json_safe(v) for v in non_null_series.head(5).tolist()]
        semantic_type = infer_column_kind(series, col_name, total_rows)

        if semantic_type == "numeric":
            numeric_columns_count += 1
        elif semantic_type in ("categorical", "boolean"):
            categorical_columns_count += 1

        # Missing value issue
        if null_count > 0:
            pct_missing = (null_count / total_rows) * 100.0 if total_rows > 0 else 0.0
            if col_name.lower() == "churn" or pct_missing > 25.0:
                sev: SeverityLevel = "critical"
            elif pct_missing > 5.0:
                sev = "high"
            else:
                sev = "medium"
            add_issue(
                category="missing_values",
                severity=sev,
                column=col_name,
                affected_count=null_count,
                title=f"Missing (NaN/Null) values in '{col_name}'",
                description=f"Column '{col_name}' has {null_count} missing value(s) ({pct_missing:.2f}%).",
                sample_row_indices=[int(i) for i in df.index[null_mask][:10].tolist()],
                recommendation=f"Impute or handle missing values in '{col_name}' using an explicit cleaning strategy.",
            )

        # Numeric-stored-as-object check
        numeric_coercion_rate = 0.0
        if not is_numeric_dtype and not is_bool_dtype and non_null_count > 0:
            stripped = non_null_series.astype(str).str.strip()
            non_blank_vals = stripped[stripped != ""]
            if len(non_blank_vals) > 0:
                parsed = pd.to_numeric(non_blank_vals, errors="coerce")
                numeric_coercion_rate = float(parsed.notna().mean())

        if blank_count > 0:
            sev_blank: SeverityLevel = "high" if numeric_coercion_rate >= 0.8 else "medium"
            add_issue(
                category="blank_whitespace",
                severity=sev_blank,
                column=col_name,
                affected_count=blank_count,
                title=f"Blank or whitespace-only strings in '{col_name}'",
                description=(
                    f"Column '{col_name}' contains {blank_count} whitespace-only string value(s) "
                    "that pandas did not treat as null on CSV load."
                ),
                sample_values=["<whitespace>"],
                sample_row_indices=blank_indices,
                recommendation=(
                    f"Convert whitespace-only entries in '{col_name}' to NA and impute/coerce safely."
                ),
            )

        if not is_numeric_dtype and not is_bool_dtype and numeric_coercion_rate >= 0.8:
            add_issue(
                category="data_type",
                severity="high",
                column=col_name,
                affected_count=total_rows,
                title=f"Numeric values stored as text ('{series.dtype}') in '{col_name}'",
                description=(
                    f"{numeric_coercion_rate * 100:.2f}% of non-blank entries in '{col_name}' parse as numbers, "
                    f"but the column loaded as '{series.dtype}' (likely due to blank or non-numeric strings)."
                ),
                sample_values=samples,
                sample_row_indices=blank_indices,
                recommendation=f"Coerce '{col_name}' to numeric float64 after resolving blank/invalid strings.",
            )

        if col_name == "SeniorCitizen" and is_numeric_dtype:
            add_issue(
                category="data_type",
                severity="info",
                column=col_name,
                affected_count=total_rows,
                title="Binary integer encoding on 'SeniorCitizen'",
                description="'SeniorCitizen' is encoded as 0/1 integers while other boolean attributes use 'Yes'/'No'.",
                sample_values=[0, 1],
                recommendation="Keep 0/1 numeric encoding for modeling or map to Yes/No only for display.",
            )

        # Categorical consistency & domain vocabulary checks
        top_categories: list[CategoryCount] = []
        if not is_numeric_dtype and not is_bool_dtype and semantic_type in ("categorical", "text"):
            non_blank_mask = (~null_mask) & (series.astype(str).str.strip() != "")
            non_blank_str = series[non_blank_mask].astype(str)
            if not non_blank_str.empty:
                # Leading/trailing whitespace check
                ws_mask = non_blank_str != non_blank_str.str.strip()
                ws_count = int(ws_mask.sum())
                if ws_count > 0:
                    add_issue(
                        category="categorical_consistency",
                        severity="medium",
                        column=col_name,
                        affected_count=ws_count,
                        title=f"Leading/trailing whitespace in '{col_name}' categories",
                        description=f"{ws_count} value(s) in '{col_name}' contain extra leading or trailing spaces.",
                        sample_values=non_blank_str[ws_mask].head(5).tolist(),
                        sample_row_indices=[int(i) for i in non_blank_str[ws_mask].index[:10].tolist()],
                        recommendation=f"Trim leading/trailing whitespace on '{col_name}'.",
                    )

                # Mixed-casing collision check
                stripped_vals = non_blank_str.str.strip()
                case_variants = stripped_vals.groupby(stripped_vals.str.lower()).nunique()
                colliding_keys = case_variants[case_variants > 1].index.tolist()
                if colliding_keys:
                    affected_case = int(stripped_vals.str.lower().isin(colliding_keys).sum())
                    sample_variants = stripped_vals[stripped_vals.str.lower().isin(colliding_keys)].unique()[:5].tolist()
                    add_issue(
                        category="categorical_consistency",
                        severity="medium",
                        column=col_name,
                        affected_count=affected_case,
                        title=f"Inconsistent category casing in '{col_name}'",
                        description=f"Detected mixed-case variants for the same category in '{col_name}'.",
                        sample_values=sample_variants,
                        recommendation=f"Standardize category casing in '{col_name}' during cleaning.",
                    )

                # Canonical Telco category check
                if col_name in TELCO_CANONICAL_CATEGORIES:
                    allowed = TELCO_CANONICAL_CATEGORIES[col_name]
                    invalid_cat_mask = ~stripped_vals.isin(allowed)
                    invalid_cat_count = int(invalid_cat_mask.sum())
                    if invalid_cat_count > 0:
                        bad_vals = stripped_vals[invalid_cat_mask].unique()[:5].tolist()
                        bad_idx = [int(i) for i in stripped_vals[invalid_cat_mask].index[:10].tolist()]
                        add_issue(
                            category="categorical_consistency",
                            severity="critical" if col_name == "Churn" else "medium",
                            column=col_name,
                            affected_count=invalid_cat_count,
                            title=f"Unexpected category values in '{col_name}'",
                            description=(
                                f"Found {invalid_cat_count} row(s) with values outside expected set "
                                f"{sorted(allowed)}."
                            ),
                            sample_values=bad_vals,
                            sample_row_indices=bad_idx,
                            recommendation=f"Normalize or filter invalid values in '{col_name}'.",
                        )

                vc = stripped_vals.value_counts().head(8)
                top_categories = [
                    CategoryCount(
                        value=str(val),
                        count=int(cnt),
                        pct=round((int(cnt) / len(stripped_vals)) * 100.0, 2),
                    )
                    for val, cnt in vc.items()
                ]

        # Numeric profiling & IQR outliers
        iqr_stats: dict[str, Any] = {
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "std": None,
            "q1": None,
            "q3": None,
            "iqr": None,
            "total_outliers": 0,
            "outlier_indices": [],
            "outlier_samples": [],
        }
        if is_numeric_dtype and not is_bool_dtype:
            iqr_stats = _compute_iqr_stats(series)
            if iqr_stats["total_outliers"] > 0:
                add_issue(
                    category="outliers",
                    severity="low",
                    column=col_name,
                    affected_count=int(iqr_stats["total_outliers"]),
                    title=f"IQR statistical outliers detected in '{col_name}'",
                    description=(
                        f"Detected {iqr_stats['total_outliers']} value(s) outside 1.5*IQR bounds "
                        f"[Q1={iqr_stats['q1']}, Q3={iqr_stats['q3']}]."
                    ),
                    sample_values=iqr_stats["outlier_samples"],
                    sample_row_indices=iqr_stats["outlier_indices"],
                    recommendation=(
                        f"Review extreme values in '{col_name}'; retain legitimate long-tenure/high-plan accounts."
                    ),
                )

        column_profiles.append(
            ColumnProfile(
                name=col_name,
                pandas_dtype=str(series.dtype),
                semantic_type=semantic_type,  # type: ignore[arg-type]
                non_null_count=non_null_count,
                null_count=null_count,
                blank_whitespace_count=blank_count,
                null_or_blank_pct=null_or_blank_pct,
                unique_count=unique_count,
                sample_values=samples,
                min_value=iqr_stats["min"],
                max_value=iqr_stats["max"],
                mean=iqr_stats["mean"],
                median=iqr_stats["median"],
                std=iqr_stats["std"],
                q1=iqr_stats["q1"],
                q3=iqr_stats["q3"],
                iqr=iqr_stats["iqr"],
                outlier_count=int(iqr_stats["total_outliers"]),
                top_categories=top_categories,
            )
        )

    # 4. Numeric range & logical cross-column consistency checks
    if "SeniorCitizen" in df.columns:
        sc_num = pd.to_numeric(df["SeniorCitizen"], errors="coerce")
        invalid_sc = df.index[sc_num.notna() & (~sc_num.isin([0, 1]))]
        if len(invalid_sc) > 0:
            add_issue(
                category="range_and_logic",
                severity="medium",
                column="SeniorCitizen",
                affected_count=len(invalid_sc),
                title="Out-of-range values in 'SeniorCitizen'",
                description=f"Found {len(invalid_sc)} value(s) in 'SeniorCitizen' outside {{0, 1}}.",
                sample_values=[to_json_safe(v) for v in df.loc[invalid_sc[:5], "SeniorCitizen"].tolist()],
                sample_row_indices=[int(i) for i in invalid_sc[:10].tolist()],
                recommendation="Restrict 'SeniorCitizen' to valid binary indicators (0 or 1).",
            )

    if "tenure" in df.columns:
        ten_num = pd.to_numeric(df["tenure"], errors="coerce")
        neg_ten = df.index[ten_num.notna() & (ten_num < 0)]
        if len(neg_ten) > 0:
            add_issue(
                category="range_and_logic",
                severity="high",
                column="tenure",
                affected_count=len(neg_ten),
                title="Negative tenure values detected",
                description=f"Found {len(neg_ten)} customer record(s) with tenure < 0.",
                sample_row_indices=[int(i) for i in neg_ten[:10].tolist()],
                recommendation="Correct or remove negative tenure values before cohort analysis.",
            )

    if "MonthlyCharges" in df.columns:
        mc_num = pd.to_numeric(df["MonthlyCharges"], errors="coerce")
        bad_mc = df.index[mc_num.notna() & (mc_num <= 0)]
        if len(bad_mc) > 0:
            add_issue(
                category="range_and_logic",
                severity="medium",
                column="MonthlyCharges",
                affected_count=len(bad_mc),
                title="Non-positive MonthlyCharges detected",
                description=f"Found {len(bad_mc)} record(s) with MonthlyCharges <= 0.",
                sample_row_indices=[int(i) for i in bad_mc[:10].tolist()],
                recommendation="Review zero or negative monthly charge records.",
            )

    if "TotalCharges" in df.columns:
        tc_num = pd.to_numeric(df["TotalCharges"], errors="coerce")
        neg_tc = df.index[tc_num.notna() & (tc_num < 0)]
        if len(neg_tc) > 0:
            add_issue(
                category="range_and_logic",
                severity="high",
                column="TotalCharges",
                affected_count=len(neg_tc),
                title="Negative TotalCharges detected",
                description=f"Found {len(neg_tc)} record(s) with TotalCharges < 0.",
                sample_row_indices=[int(i) for i in neg_tc[:10].tolist()],
                recommendation="Clamp or investigate negative TotalCharges records.",
            )

        if "tenure" in df.columns:
            ten_num = pd.to_numeric(df["tenure"], errors="coerce")
            zero_tenure_blank_tc = df.index[(ten_num == 0) & tc_num.isna()]
            if len(zero_tenure_blank_tc) > 0:
                add_issue(
                    category="range_and_logic",
                    severity="info",
                    column="TotalCharges",
                    affected_count=len(zero_tenure_blank_tc),
                    title="Missing TotalCharges corresponds to tenure = 0 customers",
                    description=(
                        f"All {len(zero_tenure_blank_tc)} row(s) with tenure == 0 have blank/missing TotalCharges, "
                        "consistent with brand-new customers prior to their first billing cycle."
                    ),
                    sample_row_indices=[int(i) for i in zero_tenure_blank_tc[:10].tolist()],
                    recommendation="Impute TotalCharges = 0.0 for tenure == 0 rows instead of dropping valid customers.",
                )

            zero_tenure_pos_tc = df.index[(ten_num == 0) & tc_num.notna() & (tc_num > 0)]
            if len(zero_tenure_pos_tc) > 0:
                add_issue(
                    category="range_and_logic",
                    severity="medium",
                    column="TotalCharges",
                    affected_count=len(zero_tenure_pos_tc),
                    title="Positive TotalCharges on tenure = 0 customers",
                    description=f"{len(zero_tenure_pos_tc)} customer(s) have tenure == 0 yet TotalCharges > 0.",
                    sample_row_indices=[int(i) for i in zero_tenure_pos_tc[:10].tolist()],
                    recommendation="Verify billing start dates for tenure = 0 accounts.",
                )

    if {"PhoneService", "MultipleLines"}.issubset(df.columns):
        ps = df["PhoneService"].astype(str).str.strip()
        ml = df["MultipleLines"].astype(str).str.strip()
        phone_conflict = df.index[
            ((ps == "No") & (ml != "No phone service")) | ((ps == "Yes") & (ml == "No phone service"))
        ]
        if len(phone_conflict) > 0:
            add_issue(
                category="range_and_logic",
                severity="medium",
                column="MultipleLines",
                affected_count=len(phone_conflict),
                title="PhoneService vs. MultipleLines inconsistency",
                description=f"{len(phone_conflict)} row(s) have conflicting PhoneService and MultipleLines states.",
                sample_row_indices=[int(i) for i in phone_conflict[:10].tolist()],
                recommendation="Align MultipleLines to 'No phone service' whenever PhoneService is 'No'.",
            )

    if "InternetService" in df.columns:
        inet = df["InternetService"].astype(str).str.strip()
        for addon in INTERNET_ADDON_COLUMNS:
            if addon in df.columns:
                addon_val = df[addon].astype(str).str.strip()
                inet_conflict = df.index[
                    ((inet == "No") & (addon_val != "No internet service"))
                    | ((inet != "No") & (addon_val == "No internet service"))
                ]
                if len(inet_conflict) > 0:
                    add_issue(
                        category="range_and_logic",
                        severity="medium",
                        column=addon,
                        affected_count=len(inet_conflict),
                        title=f"InternetService vs. '{addon}' inconsistency",
                        description=f"{len(inet_conflict)} row(s) conflict between InternetService and '{addon}'.",
                        sample_row_indices=[int(i) for i in inet_conflict[:10].tolist()],
                        recommendation=f"Ensure '{addon}' is 'No internet service' only when InternetService == 'No'.",
                    )

    # Sort issues by severity priority
    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    issues.sort(key=lambda item: (severity_rank[item.severity], -item.affected_count))

    severity_counts = SeverityCounts(
        critical=sum(1 for i in issues if i.severity == "critical"),
        high=sum(1 for i in issues if i.severity == "high"),
        medium=sum(1 for i in issues if i.severity == "medium"),
        low=sum(1 for i in issues if i.severity == "low"),
        info=sum(1 for i in issues if i.severity == "info"),
    )

    total_missing_or_blank = total_null_cells + total_blank_cells
    total_cells = total_rows * total_columns
    missing_cell_pct = round((total_missing_or_blank / total_cells) * 100.0, 4) if total_cells > 0 else 0.0

    quality_score = _compute_quality_score(
        total_rows=total_rows,
        missing_cell_pct=missing_cell_pct,
        duplicate_row_count=duplicate_row_count,
        duplicate_id_count=duplicate_customer_id_count,
        issues=issues,
    )

    summary = DatasetQualitySummary(
        total_rows=total_rows,
        total_columns=total_columns,
        duplicate_row_count=duplicate_row_count,
        duplicate_customer_id_count=duplicate_customer_id_count,
        total_null_cells=total_null_cells,
        total_blank_whitespace_cells=total_blank_cells,
        total_missing_or_blank_cells=total_missing_or_blank,
        missing_cell_pct=missing_cell_pct,
        numeric_columns_count=numeric_columns_count,
        categorical_columns_count=categorical_columns_count,
        is_telco_schema=resolved_is_telco,
        total_issues=len(issues),
        severity_counts=severity_counts,
        data_quality_score=quality_score,
    )
    return summary, issues, column_profiles


class ValidationService:
    """Orchestrates dataset validation runs and SQLite persistence."""

    def __init__(
        self,
        loader: DatasetLoaderService,
        dataset_repo: DatasetRepository,
        validation_repo: ValidationRepository,
    ) -> None:
        self.loader = loader
        self.dataset_repo = dataset_repo
        self.validation_repo = validation_repo

    def resolve_target_dataset(self, dataset_id: int | None) -> DatasetMetadata:
        """Resolve an explicit dataset_id or fall back to the active dataset."""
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

    def run_validation(self, dataset_id: int | None = None) -> ValidationRunResponse:
        """Execute validation on the target dataset and store the run in SQLite."""
        metadata = self.resolve_target_dataset(dataset_id)
        _, df = self.loader.load_dataframe(metadata.id)

        summary, issues, profiles = validate_dataframe(df, is_telco_schema=metadata.is_telco_schema)
        self.dataset_repo.update_quality_score(metadata.id, summary.data_quality_score)

        stored = self.validation_repo.create_run(
            dataset_id=metadata.id,
            data_quality_score=summary.data_quality_score,
            total_issues=summary.total_issues,
            critical_count=summary.severity_counts.critical,
            high_count=summary.severity_counts.high,
            medium_count=summary.severity_counts.medium,
            low_count=summary.severity_counts.low,
            summary=summary.model_dump(),
            issues=[issue.model_dump() for issue in issues],
            column_profiles=[profile.model_dump() for profile in profiles],
        )

        return ValidationRunResponse(
            run_id=stored["id"],
            dataset_id=metadata.id,
            dataset_name=metadata.name,
            stage=metadata.stage,
            created_at=stored["created_at"],
            summary=summary,
            issues=issues,
            column_profiles=profiles,
        )

    def get_run(self, run_id: int) -> ValidationRunResponse:
        """Fetch a persisted validation run by ID."""
        row = self.validation_repo.get_by_id(run_id)
        if row is None:
            from app.services.dataset_loader import DatasetError

            raise DatasetError(
                f"Validation run with ID {run_id} was not found.",
                error_code="VALIDATION_RUN_NOT_FOUND",
                status_code=404,
            )
        metadata = self.loader.get_dataset_metadata(row["dataset_id"])
        return ValidationRunResponse(
            run_id=row["id"],
            dataset_id=metadata.id,
            dataset_name=metadata.name,
            stage=metadata.stage,
            created_at=row["created_at"],
            summary=DatasetQualitySummary(**row["summary"]),
            issues=[ValidationIssue(**item) for item in row["issues"]],
            column_profiles=[ColumnProfile(**item) for item in row["column_profiles"]],
        )

    def get_latest_run(
        self,
        dataset_id: int | None = None,
        *,
        auto_run: bool = False,
    ) -> ValidationRunResponse:
        """Fetch the latest stored validation run, optionally running validation if none exists yet."""
        metadata = self.resolve_target_dataset(dataset_id)
        row = self.validation_repo.get_latest_for_dataset(metadata.id)
        if row is None:
            if auto_run:
                return self.run_validation(dataset_id=metadata.id)
            from app.services.dataset_loader import DatasetError

            raise DatasetError(
                f"No validation run exists yet for dataset ID {metadata.id}. Run POST /api/validation/run first.",
                error_code="VALIDATION_RUN_NOT_FOUND",
                status_code=404,
            )
        return ValidationRunResponse(
            run_id=row["id"],
            dataset_id=metadata.id,
            dataset_name=metadata.name,
            stage=metadata.stage,
            created_at=row["created_at"],
            summary=DatasetQualitySummary(**row["summary"]),
            issues=[ValidationIssue(**item) for item in row["issues"]],
            column_profiles=[ColumnProfile(**item) for item in row["column_profiles"]],
        )

    def get_history(self, dataset_id: int | None = None, limit: int = 20) -> ValidationHistoryResponse:
        """List stored validation runs."""
        rows = self.validation_repo.list_runs(dataset_id=dataset_id, limit=limit)
        items = [ValidationHistoryItem(**row) for row in rows]
        return ValidationHistoryResponse(runs=items, total_count=len(items))
