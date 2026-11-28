"""Modular Exploratory Data Analysis (EDA) and Overview KPI engine."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from app.db.repository import DatasetRepository
from app.schemas.analytics import (
    AnalyticsDatasetContext,
    AvailableFilterOptions,
    BoxPlotGroupStats,
    CategoricalChartSection,
    CategoricalEdaResponse,
    CategoryChurnBreakdown,
    CorrelationEdaResponse,
    CorrelationTargetPair,
    DistributionEdaResponse,
    EdaFilters,
    HeatmapData,
    HistogramSeries,
    NumericDistributionSection,
    OverviewKpis,
    OverviewResponse,
    PieChartData,
    ServiceAddonEdaResponse,
)
from app.schemas.dataset import DatasetMetadata
from app.services.dataset_loader import DatasetError, DatasetLoaderService

TENURE_BINS = [-1, 12, 24, 36, 48, 60, 10_000]
TENURE_LABELS = ["0-12m", "13-24m", "25-36m", "37-48m", "49-60m", "61+m"]

ALL_SERVICE_COLUMNS: tuple[str, ...] = (
    "PhoneService",
    "MultipleLines",
    "InternetService",
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
    "PaperlessBilling",
)

INTERNET_ADDON_COLUMNS: tuple[str, ...] = (
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
)


def _round_opt(value: Any, decimals: int = 2) -> float | None:
    """Safely convert scalar to rounded float or None if NaN/inf."""
    if value is None:
        return None
    try:
        num = float(value)
        if math.isnan(num) or math.isinf(num):
            return None
        return round(num, decimals)
    except (TypeError, ValueError):
        return None


def prepare_analytics_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Create an analysis-ready in-memory copy without altering any file on disk."""
    if raw_df.empty:
        raise DatasetError(
            "The selected dataset contains zero rows.",
            error_code="EMPTY_DATASET",
            status_code=400,
        )

    df = raw_df.copy(deep=True)

    # Normalize Churn target column
    churn_col = next((c for c in df.columns if str(c).strip().lower() == "churn"), None)
    if churn_col is None:
        raise DatasetError(
            "Dataset does not contain a 'Churn' column required for telecom churn analytics.",
            error_code="MISSING_TARGET_COLUMN",
            status_code=400,
        )
    if churn_col != "Churn":
        df = df.rename(columns={churn_col: "Churn"})

    df["Churn"] = df["Churn"].astype(str).str.strip().str.capitalize()
    df = df[df["Churn"].isin(["Yes", "No"])].copy()
    if df.empty:
        raise DatasetError(
            "No valid 'Yes' or 'No' records found in the 'Churn' column.",
            error_code="INVALID_TARGET_VALUES",
            status_code=400,
        )
    df["Churn_Binary"] = (df["Churn"] == "Yes").astype(int)

    # Coerce numeric columns safely in-memory (handles raw whitespace like TotalCharges=" ")
    for num_col in ("tenure", "MonthlyCharges", "TotalCharges", "SeniorCitizen"):
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(
                df[num_col].replace(r"^\s*$", np.nan, regex=True),
                errors="coerce",
            )

    if "TotalCharges" in df.columns and "tenure" in df.columns:
        zero_tenure_missing = df["TotalCharges"].isna() & (df["tenure"] == 0)
        if zero_tenure_missing.any():
            df.loc[zero_tenure_missing, "TotalCharges"] = 0.0

    # Derive readable SeniorCitizen label for categorical charts
    if "SeniorCitizen" in df.columns:
        df["SeniorCitizenLabel"] = df["SeniorCitizen"].map(
            lambda x: "Senior (1)" if x == 1 else ("Non-Senior (0)" if x == 0 else "Unknown")
        )

    # Derive tenure cohort groups
    if "tenure" in df.columns and df["tenure"].notna().any():
        df["TenureGroup"] = pd.cut(
            df["tenure"].fillna(-1),
            bins=TENURE_BINS,
            labels=TENURE_LABELS,
            ordered=True,
        ).astype(object)
        df.loc[df["tenure"].isna(), "TenureGroup"] = "Unknown"

    # Derive internet add-on bundle depth (0..6) and total active services count
    present_inet_addons = [col for col in INTERNET_ADDON_COLUMNS if col in df.columns]
    if present_inet_addons:
        df["InternetAddonCount"] = sum(
            (df[col].astype(str).str.strip() == "Yes").astype(int)
            for col in present_inet_addons
        )

    present_all_addons = [
        col for col in ("PhoneService", "MultipleLines", *INTERNET_ADDON_COLUMNS) if col in df.columns
    ]
    if present_all_addons:
        df["ActiveServicesCount"] = sum(
            (df[col].astype(str).str.strip() == "Yes").astype(int)
            for col in present_all_addons
        )

    return df


def extract_available_filters(df: pd.DataFrame) -> AvailableFilterOptions:
    """Extract sorted distinct filter values from the unfiltered dataset."""
    def _unique_str(col: str) -> list[str]:
        if col not in df.columns:
            return []
        vals = df[col].dropna().astype(str).str.strip()
        return sorted(v for v in vals.unique().tolist() if v != "")

    senior_vals: list[int] = []
    if "SeniorCitizen" in df.columns:
        senior_vals = sorted(int(v) for v in df["SeniorCitizen"].dropna().unique().tolist() if v in (0, 1))

    ten_min = int(df["tenure"].min()) if "tenure" in df.columns and df["tenure"].notna().any() else None
    ten_max = int(df["tenure"].max()) if "tenure" in df.columns and df["tenure"].notna().any() else None
    mc_min = _round_opt(df["MonthlyCharges"].min()) if "MonthlyCharges" in df.columns else None
    mc_max = _round_opt(df["MonthlyCharges"].max()) if "MonthlyCharges" in df.columns else None

    return AvailableFilterOptions(
        contracts=_unique_str("Contract"),
        internet_services=_unique_str("InternetService"),
        payment_methods=_unique_str("PaymentMethod"),
        genders=_unique_str("gender"),
        senior_citizen_values=senior_vals,
        tenure_min=ten_min,
        tenure_max=ten_max,
        monthly_charges_min=mc_min,
        monthly_charges_max=mc_max,
    )


def apply_filters(df: pd.DataFrame, filters: EdaFilters | None) -> pd.DataFrame:
    """Apply interactive EDA query filters to a prepared DataFrame."""
    if filters is None:
        return df

    mask = pd.Series(True, index=df.index)
    str_filter_map = (
        ("Contract", filters.contract),
        ("InternetService", filters.internet_service),
        ("PaymentMethod", filters.payment_method),
        ("gender", filters.gender),
        ("Churn", filters.churn),
    )
    for col, val in str_filter_map:
        if val is not None and col in df.columns:
            mask &= df[col].astype(str).str.strip().str.lower() == val.strip().lower()

    if filters.senior_citizen is not None and "SeniorCitizen" in df.columns:
        mask &= df["SeniorCitizen"] == filters.senior_citizen
    if filters.min_tenure is not None and "tenure" in df.columns:
        mask &= df["tenure"] >= filters.min_tenure
    if filters.max_tenure is not None and "tenure" in df.columns:
        mask &= df["tenure"] <= filters.max_tenure
    if filters.min_monthly_charges is not None and "MonthlyCharges" in df.columns:
        mask &= df["MonthlyCharges"] >= filters.min_monthly_charges
    if filters.max_monthly_charges is not None and "MonthlyCharges" in df.columns:
        mask &= df["MonthlyCharges"] <= filters.max_monthly_charges

    return df.loc[mask].copy()


def compute_overview_kpis(df: pd.DataFrame, data_quality_score: float | None) -> OverviewKpis:
    """Compute executive overview KPIs directly from the DataFrame."""
    total = int(len(df))
    if total == 0:
        return OverviewKpis(
            total_customers=0,
            churned_customers=0,
            retained_customers=0,
            churn_rate_pct=0.0,
            retention_rate_pct=0.0,
            data_quality_score=data_quality_score,
        )

    churned = int((df["Churn_Binary"] == 1).sum())
    retained = total - churned
    churn_rate = round((churned / total) * 100.0, 2)
    retention_rate = round((retained / total) * 100.0, 2)

    def _pct_where(col: str, target_val: Any) -> float | None:
        if col not in df.columns:
            return None
        series = df[col].dropna()
        if series.empty:
            return None
        if isinstance(target_val, (int, float)):
            cnt = int((series == target_val).sum())
        else:
            cnt = int((series.astype(str).str.strip() == str(target_val)).sum())
        return round((cnt / total) * 100.0, 2)

    total_monthly = _round_opt(df["MonthlyCharges"].sum()) if "MonthlyCharges" in df.columns else None
    churned_monthly = (
        _round_opt(df.loc[df["Churn_Binary"] == 1, "MonthlyCharges"].sum())
        if "MonthlyCharges" in df.columns
        else None
    )
    churned_monthly_pct = (
        round((churned_monthly / total_monthly) * 100.0, 2)
        if (total_monthly and churned_monthly is not None and total_monthly > 0)
        else None
    )

    return OverviewKpis(
        total_customers=total,
        churned_customers=churned,
        retained_customers=retained,
        churn_rate_pct=churn_rate,
        retention_rate_pct=retention_rate,
        avg_tenure_months=_round_opt(df["tenure"].mean()) if "tenure" in df.columns else None,
        median_tenure_months=_round_opt(df["tenure"].median()) if "tenure" in df.columns else None,
        avg_monthly_charges=_round_opt(df["MonthlyCharges"].mean()) if "MonthlyCharges" in df.columns else None,
        median_monthly_charges=_round_opt(df["MonthlyCharges"].median()) if "MonthlyCharges" in df.columns else None,
        total_monthly_charges=total_monthly,
        churned_monthly_revenue=churned_monthly,
        churned_monthly_revenue_pct=churned_monthly_pct,
        avg_total_charges=_round_opt(df["TotalCharges"].mean()) if "TotalCharges" in df.columns else None,
        median_total_charges=_round_opt(df["TotalCharges"].median()) if "TotalCharges" in df.columns else None,
        total_lifetime_charges=_round_opt(df["TotalCharges"].sum()) if "TotalCharges" in df.columns else None,
        senior_citizen_pct=_pct_where("SeniorCitizen", 1),
        fiber_optic_pct=_pct_where("InternetService", "Fiber optic"),
        month_to_month_pct=_pct_where("Contract", "Month-to-month"),
        electronic_check_pct=_pct_where("PaymentMethod", "Electronic check"),
        paperless_billing_pct=_pct_where("PaperlessBilling", "Yes"),
        avg_addon_services_count=(
            _round_opt(df["ActiveServicesCount"].mean()) if "ActiveServicesCount" in df.columns else None
        ),
        data_quality_score=data_quality_score,
    )


def compute_churn_pie(df: pd.DataFrame) -> PieChartData:
    """Build Plotly-ready pie/donut chart data for overall Churn distribution."""
    total = int(len(df))
    if total == 0:
        return PieChartData(
            title="Customer Churn Distribution",
            labels=["Retained (No)", "Churned (Yes)"],
            values=[0, 0],
            percentages=[0.0, 0.0],
        )
    churned = int((df["Churn_Binary"] == 1).sum())
    retained = total - churned
    return PieChartData(
        title="Customer Churn Distribution",
        labels=["Retained (No)", "Churned (Yes)"],
        values=[retained, churned],
        percentages=[round((retained / total) * 100.0, 2), round((churned / total) * 100.0, 2)],
    )


def compute_categorical_section(
    df: pd.DataFrame,
    column: str,
    title: str,
    *,
    ordered_categories: list[str] | None = None,
) -> CategoricalChartSection | None:
    """Build grouped bar + churn rate metrics for any categorical feature."""
    if column not in df.columns:
        return None
    if df.empty:
        return CategoricalChartSection(
            feature=column,
            title=title,
            categories=[],
            retained_counts=[],
            churned_counts=[],
            churn_rates_pct=[],
            breakdown=[],
        )

    total_rows = len(df)
    working = df.copy()
    working["_cat"] = working[column].fillna("Unknown").astype(str).str.strip()

    grouped = working.groupby("_cat", observed=False).agg(
        total=("Churn_Binary", "count"),
        churned=("Churn_Binary", "sum"),
        avg_mc=("MonthlyCharges", "mean") if "MonthlyCharges" in working.columns else ("Churn_Binary", "count"),
    )

    if ordered_categories:
        cat_order = [c for c in ordered_categories if c in grouped.index] + [
            c for c in grouped.index if c not in ordered_categories
        ]
    else:
        cat_order = grouped.sort_values("total", ascending=False).index.tolist()

    categories: list[str] = []
    retained_counts: list[int] = []
    churned_counts: list[int] = []
    churn_rates_pct: list[float] = []
    breakdown: list[CategoryChurnBreakdown] = []

    for cat in cat_order:
        row = grouped.loc[cat]
        tot = int(row["total"])
        ch = int(row["churned"])
        ret = tot - ch
        rate = round((ch / tot) * 100.0, 2) if tot > 0 else 0.0
        share = round((tot / total_rows) * 100.0, 2) if total_rows > 0 else 0.0
        avg_mc = _round_opt(row["avg_mc"]) if "MonthlyCharges" in working.columns else None

        categories.append(str(cat))
        retained_counts.append(ret)
        churned_counts.append(ch)
        churn_rates_pct.append(rate)
        breakdown.append(
            CategoryChurnBreakdown(
                category=str(cat),
                total_customers=tot,
                churned_customers=ch,
                retained_customers=ret,
                churn_rate_pct=rate,
                share_of_customers_pct=share,
                avg_monthly_charges=avg_mc,
            )
        )

    return CategoricalChartSection(
        feature=column,
        title=title,
        categories=categories,
        retained_counts=retained_counts,
        churned_counts=churned_counts,
        churn_rates_pct=churn_rates_pct,
        breakdown=breakdown,
    )


def _compute_box_group(series: pd.Series, group_label: str) -> BoxPlotGroupStats | None:
    """Compute exact quartiles, 1.5*IQR fences, and outlier points for Plotly box plots."""
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return None
    q1 = float(clean.quantile(0.25))
    median = float(clean.quantile(0.50))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr

    in_fence = clean[(clean >= lower_bound) & (clean <= upper_bound)]
    lowerfence = float(in_fence.min()) if not in_fence.empty else float(clean.min())
    upperfence = float(in_fence.max()) if not in_fence.empty else float(clean.max())
    outliers = [round(float(v), 2) for v in clean[(clean < lower_bound) | (clean > upper_bound)].head(100).tolist()]

    return BoxPlotGroupStats(
        group=group_label,
        count=int(len(clean)),
        min=round(float(clean.min()), 2),
        q1=round(q1, 2),
        median=round(median, 2),
        mean=round(float(clean.mean()), 2),
        q3=round(q3, 2),
        max=round(float(clean.max()), 2),
        lowerfence=round(lowerfence, 2),
        upperfence=round(upperfence, 2),
        outliers=outliers,
    )


def compute_numeric_distribution(
    df: pd.DataFrame,
    column: str,
    title: str,
    *,
    num_bins: int = 12,
) -> NumericDistributionSection | None:
    """Build histogram bins and box-plot summaries split by Churn status."""
    if column not in df.columns:
        return None
    valid = df.dropna(subset=[column]).copy()
    if valid.empty:
        return NumericDistributionSection(
            feature=column,
            title=title,
            histogram=HistogramSeries(
                feature=column,
                title=f"{title} Histogram",
                bin_labels=[],
                bin_edges=[],
                retained_counts=[],
                churned_counts=[],
                total_counts=[],
                churn_rates_pct=[],
            ),
            box_plots=[],
        )

    vals = valid[column].astype(float)
    min_val = float(vals.min())
    max_val = float(vals.max())
    if min_val == max_val:
        edges = np.array([min_val, max_val + 1.0])
    else:
        edges = np.linspace(min_val, max_val, num_bins + 1)

    ret_vals = valid.loc[valid["Churn_Binary"] == 0, column].astype(float).to_numpy()
    ch_vals = valid.loc[valid["Churn_Binary"] == 1, column].astype(float).to_numpy()
    ret_hist, _ = np.histogram(ret_vals, bins=edges)
    ch_hist, _ = np.histogram(ch_vals, bins=edges)

    bin_labels: list[str] = []
    retained_counts: list[int] = []
    churned_counts: list[int] = []
    total_counts: list[int] = []
    churn_rates_pct: list[float] = []

    for idx in range(len(edges) - 1):
        lo = round(float(edges[idx]), 1)
        hi = round(float(edges[idx + 1]), 1)
        r_cnt = int(ret_hist[idx])
        c_cnt = int(ch_hist[idx])
        tot = r_cnt + c_cnt
        bin_labels.append(f"{lo:g}-{hi:g}")
        retained_counts.append(r_cnt)
        churned_counts.append(c_cnt)
        total_counts.append(tot)
        churn_rates_pct.append(round((c_cnt / tot) * 100.0, 2) if tot > 0 else 0.0)

    box_plots: list[BoxPlotGroupStats] = []
    for label, sub in (
        ("All Customers", valid[column]),
        ("Retained (No)", valid.loc[valid["Churn_Binary"] == 0, column]),
        ("Churned (Yes)", valid.loc[valid["Churn_Binary"] == 1, column]),
    ):
        stats = _compute_box_group(sub, label)
        if stats is not None:
            box_plots.append(stats)

    return NumericDistributionSection(
        feature=column,
        title=title,
        overall_mean=_round_opt(vals.mean()),
        overall_median=_round_opt(vals.median()),
        overall_std=_round_opt(vals.std(ddof=1)) if len(vals) > 1 else 0.0,
        histogram=HistogramSeries(
            feature=column,
            title=f"{title} Distribution by Churn",
            bin_labels=bin_labels,
            bin_edges=[round(float(e), 2) for e in edges.tolist()],
            retained_counts=retained_counts,
            churned_counts=churned_counts,
            total_counts=total_counts,
            churn_rates_pct=churn_rates_pct,
        ),
        box_plots=box_plots,
    )


def compute_correlations(df: pd.DataFrame) -> CorrelationEdaResponse:
    """Compute Pearson & Spearman correlation heatmaps plus Contract x Tenure heatmap."""
    candidate_cols = [
        col
        for col in ("SeniorCitizen", "tenure", "MonthlyCharges", "TotalCharges", "InternetAddonCount", "Churn_Binary")
        if col in df.columns and df[col].notna().sum() >= 3
    ]

    def _build_corr_heatmap(method: str, title: str) -> HeatmapData:
        if len(candidate_cols) < 2 or df.empty:
            return HeatmapData(
                title=title,
                x_labels=candidate_cols,
                y_labels=candidate_cols,
                z_matrix=[],
                text_matrix=[],
                value_label="r" if method == "pearson" else "rho",
            )
        corr_df = df[candidate_cols].corr(method=method)
        z_matrix: list[list[float | None]] = []
        text_matrix: list[list[str]] = []
        for row_col in candidate_cols:
            z_row: list[float | None] = []
            t_row: list[str] = []
            for col_col in candidate_cols:
                val = _round_opt(corr_df.loc[row_col, col_col], 3)
                z_row.append(val)
                t_row.append(f"{val:.2f}" if val is not None else "N/A")
            z_matrix.append(z_row)
            text_matrix.append(t_row)
        return HeatmapData(
            title=title,
            x_labels=candidate_cols,
            y_labels=candidate_cols,
            z_matrix=z_matrix,
            text_matrix=text_matrix,
            value_label="r" if method == "pearson" else "rho",
        )

    pearson_hm = _build_corr_heatmap("pearson", "Numeric Feature Correlation Matrix (Pearson)")
    spearman_hm = _build_corr_heatmap("spearman", "Numeric Feature Correlation Matrix (Spearman)")

    churn_correlations: list[CorrelationTargetPair] = []
    if "Churn_Binary" in candidate_cols and not df.empty:
        p_corr = df[candidate_cols].corr(method="pearson")["Churn_Binary"]
        s_corr = df[candidate_cols].corr(method="spearman")["Churn_Binary"]
        for col in candidate_cols:
            if col == "Churn_Binary":
                continue
            p_val = _round_opt(p_corr.get(col), 3)
            s_val = _round_opt(s_corr.get(col), 3)
            if p_val is None or abs(p_val) < 0.05:
                direction = "neutral"
            elif p_val > 0:
                direction = "positive"
            else:
                direction = "negative"
            churn_correlations.append(
                CorrelationTargetPair(
                    feature=col,
                    pearson_r=p_val,
                    spearman_rho=s_val,
                    direction=direction,
                )
            )
        churn_correlations.sort(key=lambda item: abs(item.pearson_r or 0.0), reverse=True)

    # 2D Segment Heatmap: Contract x TenureGroup Churn Rate (%)
    contract_tenure_hm: HeatmapData | None = None
    if {"Contract", "TenureGroup", "Churn_Binary"}.issubset(df.columns) and not df.empty:
        contracts = ["Month-to-month", "One year", "Two year"]
        present_contracts = [c for c in contracts if c in df["Contract"].unique()] + [
            str(c) for c in df["Contract"].dropna().unique() if str(c) not in contracts
        ]
        present_tenures = [t for t in TENURE_LABELS if t in df["TenureGroup"].unique()]
        z_mat: list[list[float | None]] = []
        t_mat: list[list[str]] = []
        for contract in present_contracts:
            z_row: list[float | None] = []
            t_row: list[str] = []
            for t_grp in present_tenures:
                sub = df[(df["Contract"] == contract) & (df["TenureGroup"] == t_grp)]
                if sub.empty:
                    z_row.append(None)
                    t_row.append("n=0")
                else:
                    rate = round(float(sub["Churn_Binary"].mean()) * 100.0, 1)
                    z_row.append(rate)
                    t_row.append(f"{rate}% (n={len(sub)})")
            z_mat.append(z_row)
            t_mat.append(t_row)

        contract_tenure_hm = HeatmapData(
            title="Churn Rate (%) by Contract Type & Tenure Cohort",
            x_labels=present_tenures,
            y_labels=present_contracts,
            z_matrix=z_mat,
            text_matrix=t_mat,
            value_label="Churn Rate (%)",
        )

    # Context placeholder filled by AnalyticsService
    dummy_context = AnalyticsDatasetContext(
        dataset_id=0,
        dataset_name="",
        stage="cleaned",
        is_cleaned_dataset=True,
        total_rows_unfiltered=len(df),
        total_rows_filtered=len(df),
    )
    return CorrelationEdaResponse(
        context=dummy_context,
        filters_applied=EdaFilters(),
        pearson_heatmap=pearson_hm,
        spearman_heatmap=spearman_hm,
        churn_correlations=churn_correlations,
        contract_tenure_heatmap=contract_tenure_hm,
    )


class EdaService:
    """Orchestrates dataset resolution, filtering, KPIs, and EDA chart generation."""

    def __init__(self, loader: DatasetLoaderService, dataset_repo: DatasetRepository) -> None:
        self.loader = loader
        self.dataset_repo = dataset_repo

    def resolve_analytics_dataset(
        self,
        *,
        dataset_id: int | None = None,
        require_cleaned: bool = False,
    ) -> tuple[DatasetMetadata, bool, str | None]:
        """Resolve cleaned dataset when available, with controlled fallback to raw."""
        if dataset_id is not None:
            meta = self.loader.get_dataset_metadata(dataset_id)
            if require_cleaned and meta.stage != "cleaned":
                raise DatasetError(
                    f"Dataset ID {dataset_id} is '{meta.stage}', not cleaned. Run POST /api/cleaning/run first.",
                    error_code="CLEANING_REQUIRED",
                    status_code=400,
                )
            notice = (
                "Using raw dataset with in-memory numeric coercion."
                if meta.stage == "raw"
                else None
            )
            return meta, meta.stage == "raw", notice

        active = self.dataset_repo.get_active()
        if active is not None and active["stage"] == "cleaned":
            return DatasetMetadata(**active), False, None

        # Prefer cleaned child of active raw dataset, or latest cleaned dataset overall
        if active is not None:
            cleaned_child = self.dataset_repo.get_latest_cleaned(parent_dataset_id=active["id"])
            if cleaned_child is not None:
                return (
                    DatasetMetadata(**cleaned_child),
                    False,
                    f"Resolved to cleaned dataset '{cleaned_child['name']}' (ID {cleaned_child['id']}) derived from active raw dataset.",
                )

        latest_cleaned = self.dataset_repo.get_latest_cleaned()
        if latest_cleaned is not None:
            return (
                DatasetMetadata(**latest_cleaned),
                False,
                f"Resolved to latest cleaned dataset '{latest_cleaned['name']}' (ID {latest_cleaned['id']}).",
            )

        if active is None:
            raise DatasetError(
                "No dataset is registered. Scan backend/data/raw/ or upload a dataset first.",
                error_code="NO_ACTIVE_DATASET",
                status_code=400,
            )

        if require_cleaned:
            raise DatasetError(
                "No cleaned dataset exists yet. Run POST /api/cleaning/run first or set require_cleaned=false.",
                error_code="CLEANING_REQUIRED",
                status_code=400,
            )

        return (
            DatasetMetadata(**active),
            True,
            "No cleaned dataset found; falling back to active raw dataset with safe in-memory numeric coercion.",
        )

    def load_prepared(
        self,
        *,
        dataset_id: int | None = None,
        require_cleaned: bool = False,
        filters: EdaFilters | None = None,
    ) -> tuple[AnalyticsDatasetContext, pd.DataFrame, pd.DataFrame, AvailableFilterOptions]:
        """Load dataset, prepare DataFrame, extract filter options, and apply filters."""
        meta, fallback_used, notice = self.resolve_analytics_dataset(
            dataset_id=dataset_id,
            require_cleaned=require_cleaned,
        )
        _, raw_df = self.loader.load_dataframe(meta.id)
        prepared_df = prepare_analytics_dataframe(raw_df)
        available_filters = extract_available_filters(prepared_df)
        filtered_df = apply_filters(prepared_df, filters)

        context = AnalyticsDatasetContext(
            dataset_id=meta.id,
            dataset_name=meta.name,
            stage=meta.stage,
            is_cleaned_dataset=(meta.stage == "cleaned"),
            fallback_used=fallback_used,
            notice=notice,
            total_rows_unfiltered=int(len(prepared_df)),
            total_rows_filtered=int(len(filtered_df)),
            data_quality_score=meta.data_quality_score,
        )
        return context, prepared_df, filtered_df, available_filters

    def build_overview_from_df(
        self,
        context: AnalyticsDatasetContext,
        filtered_df: pd.DataFrame,
    ) -> OverviewResponse:
        kpis = compute_overview_kpis(filtered_df, context.data_quality_score)
        return OverviewResponse(
            context=context,
            kpis=kpis,
            churn_donut=compute_churn_pie(filtered_df),
            contract_summary=compute_categorical_section(
                filtered_df,
                "Contract",
                "Churn by Contract Type",
                ordered_categories=["Month-to-month", "One year", "Two year"],
            ),
            tenure_cohort_summary=compute_categorical_section(
                filtered_df,
                "TenureGroup",
                "Churn by Tenure Cohort",
                ordered_categories=TENURE_LABELS,
            ),
        )

    def get_overview(
        self,
        *,
        dataset_id: int | None = None,
        require_cleaned: bool = False,
        filters: EdaFilters | None = None,
    ) -> OverviewResponse:
        context, _, filtered_df, _ = self.load_prepared(
            dataset_id=dataset_id,
            require_cleaned=require_cleaned,
            filters=filters,
        )
        return self.build_overview_from_df(context, filtered_df)

    def build_categorical_from_df(
        self,
        context: AnalyticsDatasetContext,
        filtered_df: pd.DataFrame,
        available_filters: AvailableFilterOptions,
        filters: EdaFilters | None = None,
    ) -> CategoricalEdaResponse:
        return CategoricalEdaResponse(
            context=context,
            filters_applied=filters or EdaFilters(),
            available_filters=available_filters,
            churn_distribution=compute_churn_pie(filtered_df),
            by_contract=compute_categorical_section(
                filtered_df,
                "Contract",
                "Churn by Contract Type",
                ordered_categories=["Month-to-month", "One year", "Two year"],
            ),
            by_internet_service=compute_categorical_section(
                filtered_df,
                "InternetService",
                "Churn by Internet Service",
                ordered_categories=["Fiber optic", "DSL", "No"],
            ),
            by_payment_method=compute_categorical_section(
                filtered_df,
                "PaymentMethod",
                "Churn by Payment Method",
            ),
            by_senior_citizen=compute_categorical_section(
                filtered_df,
                "SeniorCitizenLabel",
                "Churn by Senior Citizen Status",
                ordered_categories=["Non-Senior (0)", "Senior (1)"],
            ),
            by_gender=compute_categorical_section(filtered_df, "gender", "Churn by Gender"),
            by_partner=compute_categorical_section(filtered_df, "Partner", "Churn by Partner Status"),
            by_dependents=compute_categorical_section(filtered_df, "Dependents", "Churn by Dependents Status"),
            by_paperless_billing=compute_categorical_section(
                filtered_df, "PaperlessBilling", "Churn by Paperless Billing"
            ),
        )

    def get_categorical_eda(
        self,
        *,
        dataset_id: int | None = None,
        require_cleaned: bool = False,
        filters: EdaFilters | None = None,
    ) -> CategoricalEdaResponse:
        context, _, filtered_df, available_filters = self.load_prepared(
            dataset_id=dataset_id,
            require_cleaned=require_cleaned,
            filters=filters,
        )
        return self.build_categorical_from_df(context, filtered_df, available_filters, filters)

    def build_distribution_from_df(
        self,
        context: AnalyticsDatasetContext,
        filtered_df: pd.DataFrame,
        filters: EdaFilters | None = None,
    ) -> DistributionEdaResponse:
        return DistributionEdaResponse(
            context=context,
            filters_applied=filters or EdaFilters(),
            by_tenure_group=compute_categorical_section(
                filtered_df,
                "TenureGroup",
                "Churn by Tenure Cohort",
                ordered_categories=TENURE_LABELS,
            ),
            tenure_distribution=compute_numeric_distribution(filtered_df, "tenure", "Customer Tenure (Months)"),
            monthly_charges_distribution=compute_numeric_distribution(
                filtered_df, "MonthlyCharges", "Monthly Charges ($)"
            ),
            total_charges_distribution=compute_numeric_distribution(
                filtered_df, "TotalCharges", "Total Charges ($)"
            ),
        )

    def get_distribution_eda(
        self,
        *,
        dataset_id: int | None = None,
        require_cleaned: bool = False,
        filters: EdaFilters | None = None,
    ) -> DistributionEdaResponse:
        context, _, filtered_df, _ = self.load_prepared(
            dataset_id=dataset_id,
            require_cleaned=require_cleaned,
            filters=filters,
        )
        return self.build_distribution_from_df(context, filtered_df, filters)

    def build_service_from_df(
        self,
        context: AnalyticsDatasetContext,
        filtered_df: pd.DataFrame,
        filters: EdaFilters | None = None,
    ) -> ServiceAddonEdaResponse:
        service_breakdowns: list[CategoricalChartSection] = []
        for col in ALL_SERVICE_COLUMNS:
            section = compute_categorical_section(filtered_df, col, f"Churn by {col}")
            if section is not None:
                service_breakdowns.append(section)

        bundle_depth = None
        if "InternetAddonCount" in filtered_df.columns:
            tmp = filtered_df.copy()
            tmp["AddonBundleLabel"] = tmp["InternetAddonCount"].astype(int).astype(str) + " add-on(s)"
            ordered = [f"{i} add-on(s)" for i in range(0, 7)]
            bundle_depth = compute_categorical_section(
                tmp,
                "AddonBundleLabel",
                "Churn by Internet Add-on Bundle Depth",
                ordered_categories=ordered,
            )

        return ServiceAddonEdaResponse(
            context=context,
            filters_applied=filters or EdaFilters(),
            service_breakdowns=service_breakdowns,
            addon_bundle_depth=bundle_depth,
        )

    def get_service_eda(
        self,
        *,
        dataset_id: int | None = None,
        require_cleaned: bool = False,
        filters: EdaFilters | None = None,
    ) -> ServiceAddonEdaResponse:
        context, _, filtered_df, _ = self.load_prepared(
            dataset_id=dataset_id,
            require_cleaned=require_cleaned,
            filters=filters,
        )
        return self.build_service_from_df(context, filtered_df, filters)

    def build_correlation_from_df(
        self,
        context: AnalyticsDatasetContext,
        filtered_df: pd.DataFrame,
        filters: EdaFilters | None = None,
    ) -> CorrelationEdaResponse:
        result = compute_correlations(filtered_df)
        result.context = context
        result.filters_applied = filters or EdaFilters()
        return result

    def get_correlation_eda(
        self,
        *,
        dataset_id: int | None = None,
        require_cleaned: bool = False,
        filters: EdaFilters | None = None,
    ) -> CorrelationEdaResponse:
        context, _, filtered_df, _ = self.load_prepared(
            dataset_id=dataset_id,
            require_cleaned=require_cleaned,
            filters=filters,
        )
        return self.build_correlation_from_df(context, filtered_df, filters)
