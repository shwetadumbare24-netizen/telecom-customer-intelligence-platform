"""Pydantic schemas for Overview KPIs, Exploratory Data Analysis (EDA), and Business Insights."""

from typing import Any, Literal
from pydantic import BaseModel, Field


class AnalyticsDatasetContext(BaseModel):
    """Identifies which dataset powered the analytics response and any fallback notice."""

    dataset_id: int
    dataset_name: str
    stage: Literal["raw", "cleaned"]
    is_cleaned_dataset: bool
    fallback_used: bool = False
    notice: str | None = None
    total_rows_unfiltered: int
    total_rows_filtered: int
    data_quality_score: float | None = None


class EdaFilters(BaseModel):
    """Interactive filter parameters applied prior to EDA metric and chart calculations."""

    contract: str | None = None
    internet_service: str | None = None
    payment_method: str | None = None
    senior_citizen: int | None = Field(default=None, ge=0, le=1)
    gender: str | None = None
    churn: Literal["Yes", "No"] | None = None
    min_tenure: int | None = Field(default=None, ge=0)
    max_tenure: int | None = Field(default=None, ge=0)
    min_monthly_charges: float | None = Field(default=None, ge=0.0)
    max_monthly_charges: float | None = Field(default=None, ge=0.0)


class AvailableFilterOptions(BaseModel):
    """Distinct filter values observed in the unfiltered dataset."""

    contracts: list[str] = Field(default_factory=list)
    internet_services: list[str] = Field(default_factory=list)
    payment_methods: list[str] = Field(default_factory=list)
    genders: list[str] = Field(default_factory=list)
    senior_citizen_values: list[int] = Field(default_factory=list)
    tenure_min: int | None = None
    tenure_max: int | None = None
    monthly_charges_min: float | None = None
    monthly_charges_max: float | None = None


class OverviewKpis(BaseModel):
    """Executive overview KPIs computed directly from the active dataset."""

    total_customers: int
    churned_customers: int
    retained_customers: int
    churn_rate_pct: float
    retention_rate_pct: float
    avg_tenure_months: float | None = None
    median_tenure_months: float | None = None
    avg_monthly_charges: float | None = None
    median_monthly_charges: float | None = None
    total_monthly_charges: float | None = None
    churned_monthly_revenue: float | None = None
    churned_monthly_revenue_pct: float | None = None
    avg_total_charges: float | None = None
    median_total_charges: float | None = None
    total_lifetime_charges: float | None = None
    senior_citizen_pct: float | None = None
    fiber_optic_pct: float | None = None
    month_to_month_pct: float | None = None
    electronic_check_pct: float | None = None
    paperless_billing_pct: float | None = None
    avg_addon_services_count: float | None = None
    data_quality_score: float | None = None


# --- Chart-ready Plotly payloads ---


class PieChartData(BaseModel):
    """Plotly-ready pie/donut chart payload."""

    title: str
    labels: list[str]
    values: list[int]
    percentages: list[float]


class CategoryChurnBreakdown(BaseModel):
    """Single category slice showing volume and churn metrics."""

    category: str
    total_customers: int
    churned_customers: int
    retained_customers: int
    churn_rate_pct: float
    share_of_customers_pct: float
    avg_monthly_charges: float | None = None


class CategoricalChartSection(BaseModel):
    """Grouped bar + churn-rate chart data for a categorical feature."""

    feature: str
    title: str
    categories: list[str]
    retained_counts: list[int]
    churned_counts: list[int]
    churn_rates_pct: list[float]
    breakdown: list[CategoryChurnBreakdown]


class HistogramSeries(BaseModel):
    """Plotly-ready histogram bin centers, labels, and churn-split frequencies."""

    feature: str
    title: str
    bin_labels: list[str]
    bin_edges: list[float]
    retained_counts: list[int]
    churned_counts: list[int]
    total_counts: list[int]
    churn_rates_pct: list[float]


class BoxPlotGroupStats(BaseModel):
    """Exact five-number summary and fences for Plotly box plots."""

    group: str
    count: int
    min: float
    q1: float
    median: float
    mean: float
    q3: float
    max: float
    lowerfence: float
    upperfence: float
    outliers: list[float] = Field(default_factory=list)


class NumericDistributionSection(BaseModel):
    """Histogram, box-plot groups, and summary statistics for a numeric feature."""

    feature: str
    title: str
    overall_mean: float | None = None
    overall_median: float | None = None
    overall_std: float | None = None
    histogram: HistogramSeries
    box_plots: list[BoxPlotGroupStats]


class HeatmapData(BaseModel):
    """Plotly-ready 2D matrix heatmap payload."""

    title: str
    x_labels: list[str]
    y_labels: list[str]
    z_matrix: list[list[float | None]]
    text_matrix: list[list[str]] = Field(default_factory=list)
    value_label: str


class CorrelationTargetPair(BaseModel):
    """Correlation of a numeric feature against binary Churn (Yes=1, No=0)."""

    feature: str
    pearson_r: float | None = None
    spearman_rho: float | None = None
    direction: Literal["positive", "negative", "neutral"]


# --- Endpoint response contracts ---


class OverviewResponse(BaseModel):
    """Overview Dashboard KPIs and core summary charts."""

    context: AnalyticsDatasetContext
    kpis: OverviewKpis
    churn_donut: PieChartData
    contract_summary: CategoricalChartSection | None = None
    tenure_cohort_summary: CategoricalChartSection | None = None


class CategoricalEdaResponse(BaseModel):
    """Categorical churn breakdowns and chart payloads."""

    context: AnalyticsDatasetContext
    filters_applied: EdaFilters
    available_filters: AvailableFilterOptions
    churn_distribution: PieChartData
    by_contract: CategoricalChartSection | None = None
    by_internet_service: CategoricalChartSection | None = None
    by_payment_method: CategoricalChartSection | None = None
    by_senior_citizen: CategoricalChartSection | None = None
    by_gender: CategoricalChartSection | None = None
    by_partner: CategoricalChartSection | None = None
    by_dependents: CategoricalChartSection | None = None
    by_paperless_billing: CategoricalChartSection | None = None


class DistributionEdaResponse(BaseModel):
    """Numeric distributions, tenure cohorts, histograms, and box-plot payloads."""

    context: AnalyticsDatasetContext
    filters_applied: EdaFilters
    by_tenure_group: CategoricalChartSection | None = None
    tenure_distribution: NumericDistributionSection | None = None
    monthly_charges_distribution: NumericDistributionSection | None = None
    total_charges_distribution: NumericDistributionSection | None = None


class ServiceAddonEdaResponse(BaseModel):
    """Service-level and add-on bundle depth analysis."""

    context: AnalyticsDatasetContext
    filters_applied: EdaFilters
    service_breakdowns: list[CategoricalChartSection] = Field(default_factory=list)
    addon_bundle_depth: CategoricalChartSection | None = None


class CorrelationEdaResponse(BaseModel):
    """Numeric correlations and 2D segment risk heatmap."""

    context: AnalyticsDatasetContext
    filters_applied: EdaFilters
    pearson_heatmap: HeatmapData
    spearman_heatmap: HeatmapData
    churn_correlations: list[CorrelationTargetPair] = Field(default_factory=list)
    contract_tenure_heatmap: HeatmapData | None = None


# --- Business Insights ---


class StatisticalFinding(BaseModel):
    """Observed statistical finding backed strictly by dataset calculations."""

    finding_id: str
    category: str
    headline: str
    metric_summary: str
    evidence: dict[str, Any]
    statistical_test: str | None = None
    p_value: float | None = None
    is_statistically_significant: bool | None = None
    severity: Literal["high", "medium", "low"]


class BusinessRecommendation(BaseModel):
    """Actionable business recommendation linked to observed statistical findings."""

    recommendation_id: str
    priority: Literal["P1", "P2", "P3"]
    title: str
    target_segment: str
    linked_finding_ids: list[str]
    action_plan: str
    rationale: str
    impacted_customers: int
    estimated_monthly_revenue_at_risk: float | None = None


class HighRiskSegment(BaseModel):
    """Composite customer segment exhibiting elevated churn compared to baseline."""

    segment_name: str
    criteria: dict[str, str]
    customer_count: int
    churned_count: int
    churn_rate_pct: float
    lift_vs_baseline: float
    monthly_revenue_at_risk: float


class BusinessInsightsResponse(BaseModel):
    """Automated statistical findings separated cleanly from business recommendations."""

    context: AnalyticsDatasetContext
    baseline_churn_rate_pct: float
    total_monthly_revenue_at_risk: float | None = None
    statistical_findings: list[StatisticalFinding]
    business_recommendations: list[BusinessRecommendation]
    high_risk_segments: list[HighRiskSegment]


class ConsolidatedAnalyticsResponse(BaseModel):
    """Unified analytics payload combining Overview KPIs, EDA, and Business Insights."""

    overview: OverviewResponse
    categorical_eda: CategoricalEdaResponse
    distribution_eda: DistributionEdaResponse
    service_eda: ServiceAddonEdaResponse
    correlation_eda: CorrelationEdaResponse
    insights: BusinessInsightsResponse
