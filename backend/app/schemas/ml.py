"""Pydantic schemas for Machine Learning training, evaluation, explainability, and prediction."""

from typing import Any, Literal
from pydantic import BaseModel, Field

AlgorithmType = Literal["logistic_regression", "random_forest", "gradient_boosting"]
SelectionMetricType = Literal["roc_auc", "f1_score", "recall", "composite"]
RiskLevelType = Literal["Low", "Medium", "High"]


class ModelTrainRequest(BaseModel):
    """Configuration payload for training and comparing churn classification models."""

    dataset_id: int | None = None
    test_size: float = Field(default=0.2, ge=0.1, le=0.4)
    random_state: int = Field(default=42, ge=0)
    algorithms: list[AlgorithmType] = Field(
        default_factory=lambda: ["logistic_regression", "random_forest", "gradient_boosting"],
        min_length=1,
    )
    class_weight_mode: Literal["balanced", "none"] = "balanced"
    selection_metric: SelectionMetricType = "roc_auc"
    activate_best_model: bool = True


class EvaluationMetrics(BaseModel):
    """Hold-out test-set classification metrics."""

    accuracy: float
    precision: float
    recall: float
    f1_score: float
    roc_auc: float
    pr_auc: float
    selection_score: float


class ConfusionMatrixData(BaseModel):
    """Confusion matrix counts for binary churn classification."""

    labels: list[str]
    matrix: list[list[int]]
    tn: int
    fp: int
    fn: int
    tp: int


class CurveData(BaseModel):
    """Coordinates for Plotly ROC and Precision-Recall curves."""

    x_label: str
    y_label: str
    x: list[float]
    y: list[float]
    thresholds: list[float] = Field(default_factory=list)


class FeatureImportanceItem(BaseModel):
    """Model-level feature importance or coefficient summary."""

    feature: str
    original_column: str
    importance: float
    direction: Literal["increases_churn", "decreases_churn", "neutral"]
    raw_coefficient: float | None = None


class ColumnImportanceItem(BaseModel):
    """Aggregated importance per raw input column."""

    column: str
    importance: float


class TrainedModelSummary(BaseModel):
    """Complete evaluation and metadata summary for a trained model run."""

    run_id: int
    training_batch_id: str
    dataset_id: int
    dataset_name: str | None = None
    algorithm: AlgorithmType
    display_name: str
    target_column: str
    test_size: float
    random_state: int
    train_samples: int
    test_samples: int
    positive_class_rate_train: float
    positive_class_rate_test: float
    balancing_strategy: str
    selection_metric: str
    metrics: EvaluationMetrics
    confusion_matrix: ConfusionMatrixData
    classification_report: dict[str, Any]
    roc_curve: CurveData
    pr_curve: CurveData
    feature_importance: list[FeatureImportanceItem]
    column_importance: list[ColumnImportanceItem]
    feature_columns: list[str]
    is_best_in_batch: bool
    is_active: bool
    model_artifact_path: str
    created_at: str


class TrainComparisonResponse(BaseModel):
    """Response returned after training and comparing multiple ML models."""

    training_batch_id: str
    dataset_id: int
    dataset_name: str
    selection_metric: str
    best_model_run_id: int
    best_algorithm: AlgorithmType
    best_display_name: str
    models: list[TrainedModelSummary]
    comparison_notes: list[str]


class ModelHistoryItem(BaseModel):
    """Compact model run entry for history and comparison tables."""

    run_id: int
    training_batch_id: str
    dataset_id: int
    dataset_name: str | None = None
    algorithm: str
    display_name: str
    metrics: EvaluationMetrics
    is_best_in_batch: bool
    is_active: bool
    created_at: str


class ModelHistoryResponse(BaseModel):
    """List of persisted model training runs."""

    models: list[ModelHistoryItem]
    active_model_run_id: int | None = None
    total_count: int


class FeatureImportanceResponse(BaseModel):
    """Feature and column-level explainability payload for a trained model."""

    run_id: int
    algorithm: str
    display_name: str
    feature_importance: list[FeatureImportanceItem]
    column_importance: list[ColumnImportanceItem]


# --- Prediction & Risk Analysis ---


class SinglePredictionRequest(BaseModel):
    """Request payload for predicting churn probability for one customer."""

    model_run_id: int | None = None
    customer: dict[str, Any]


class BulkPredictionRequest(BaseModel):
    """Request payload for scoring multiple customer feature records."""

    model_run_id: int | None = None
    customers: list[dict[str, Any]] = Field(min_length=1, max_length=1000)


class PredictionFactor(BaseModel):
    """Feature-level contribution explaining an individual prediction."""

    feature: str
    customer_value: Any
    contribution_score: float
    effect: Literal["increases_risk", "decreases_risk", "neutral"]
    explanation: str


class SinglePredictionResponse(BaseModel):
    """Probabilistic churn prediction and explanation for a single customer."""

    customer_id: str | None = None
    model_run_id: int
    algorithm: str
    display_name: str
    churn_probability: float
    churn_probability_pct: float
    predicted_churn: Literal["Yes", "No"]
    risk_level: RiskLevelType
    risk_thresholds_note: str
    disclaimer: str
    top_factors: list[PredictionFactor]


class RiskDistributionSummary(BaseModel):
    """Counts and percentages across Low, Medium, and High risk tiers."""

    low_count: int
    medium_count: int
    high_count: int
    low_pct: float
    medium_pct: float
    high_pct: float


class BulkPredictionResponse(BaseModel):
    """Response returned after scoring multiple customer records."""

    model_run_id: int
    algorithm: str
    display_name: str
    total_scored: int
    predicted_churn_count: int
    avg_churn_probability_pct: float
    risk_distribution: RiskDistributionSummary
    predictions: list[SinglePredictionResponse]
    disclaimer: str


class RiskSegmentSummary(BaseModel):
    """Predicted churn risk breakdown for a categorical dimension."""

    category: str
    customer_count: int
    high_risk_count: int
    avg_predicted_probability_pct: float
    monthly_revenue_at_high_risk: float | None = None


class HighRiskCustomerItem(BaseModel):
    """Existing customer record with highest predicted churn risk."""

    customer_id: str
    contract: str | None = None
    tenure: float | None = None
    monthly_charges: float | None = None
    internet_service: str | None = None
    payment_method: str | None = None
    actual_churn: str | None = None
    churn_probability_pct: float
    risk_level: RiskLevelType


class CustomerRiskSummaryResponse(BaseModel):
    """Dataset-wide customer churn risk analysis powered by a trained model."""

    dataset_id: int
    dataset_name: str
    model_run_id: int
    algorithm: str
    display_name: str
    total_customers: int
    avg_churn_probability_pct: float
    risk_distribution: RiskDistributionSummary
    total_monthly_revenue: float | None = None
    high_risk_monthly_revenue: float | None = None
    medium_risk_monthly_revenue: float | None = None
    risk_by_contract: list[RiskSegmentSummary] = Field(default_factory=list)
    risk_by_internet_service: list[RiskSegmentSummary] = Field(default_factory=list)
    top_high_risk_customers: list[HighRiskCustomerItem] = Field(default_factory=list)
    risk_thresholds_note: str
    disclaimer: str
