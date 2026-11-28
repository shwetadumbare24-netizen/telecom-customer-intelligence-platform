"""Phase 3 verification tests: Overview KPIs, EDA charts, filters, insights, and edge cases."""

from pathlib import Path

import pandas as pd

from app.config import EXPECTED_TELCO_COLUMNS, Settings


def _write_analytics_fixture_csv(path: Path) -> None:
    """Create a deterministic 12-row Telco fixture with clear contract/tenure/payment patterns."""
    rows = [
        # 6 Month-to-month customers (5 churned, 1 retained)
        ["C01", "Female", 1, "No", "No", 1, "Yes", "No", "Fiber optic", "No", "No", "No", "No", "Yes", "No", "Month-to-month", "Yes", "Electronic check", 90.0, "90.0", "Yes"],
        ["C02", "Male", 1, "No", "No", 2, "Yes", "Yes", "Fiber optic", "No", "No", "No", "No", "Yes", "Yes", "Month-to-month", "Yes", "Electronic check", 100.0, "200.0", "Yes"],
        ["C03", "Female", 0, "No", "No", 4, "Yes", "No", "Fiber optic", "No", "No", "No", "No", "No", "No", "Month-to-month", "Yes", "Electronic check", 75.0, "300.0", "Yes"],
        ["C04", "Male", 1, "Yes", "No", 5, "Yes", "No", "Fiber optic", "No", "No", "No", "No", "No", "No", "Month-to-month", "Yes", "Electronic check", 80.0, "400.0", "Yes"],
        ["C05", "Female", 0, "No", "No", 8, "Yes", "No", "DSL", "No", "No", "No", "No", "No", "No", "Month-to-month", "No", "Mailed check", 50.0, "400.0", "Yes"],
        ["C06", "Male", 0, "Yes", "Yes", 10, "Yes", "No", "DSL", "Yes", "Yes", "No", "Yes", "No", "No", "Month-to-month", "No", "Bank transfer (automatic)", 55.0, "550.0", "No"],
        # 3 One year customers (0 churned)
        ["C07", "Female", 0, "Yes", "Yes", 24, "Yes", "Yes", "DSL", "Yes", "Yes", "Yes", "Yes", "No", "No", "One year", "No", "Bank transfer (automatic)", 60.0, "1440.0", "No"],
        ["C08", "Male", 0, "Yes", "No", 30, "Yes", "No", "No", "No internet service", "No internet service", "No internet service", "No internet service", "No internet service", "No internet service", "One year", "No", "Credit card (automatic)", 20.0, "600.0", "No"],
        ["C09", "Female", 0, "No", "No", 36, "No", "No phone service", "DSL", "Yes", "No", "Yes", "Yes", "No", "No", "One year", "Yes", "Mailed check", 45.0, "1620.0", "No"],
        # 3 Two year customers (0 churned, including 1 tenure=0 blank TotalCharges)
        ["C10", "Male", 0, "Yes", "Yes", 0, "Yes", "No", "No", "No internet service", "No internet service", "No internet service", "No internet service", "No internet service", "No internet service", "Two year", "No", "Mailed check", 20.0, " ", "No"],
        ["C11", "Female", 0, "Yes", "Yes", 62, "Yes", "Yes", "Fiber optic", "Yes", "Yes", "Yes", "Yes", "Yes", "Yes", "Two year", "No", "Credit card (automatic)", 110.0, "6820.0", "No"],
        ["C12", "Male", 0, "Yes", "No", 65, "Yes", "Yes", "DSL", "Yes", "Yes", "Yes", "Yes", "Yes", "No", "Two year", "No", "Bank transfer (automatic)", 75.0, "4875.0", "No"],
    ]
    pd.DataFrame(rows, columns=list(EXPECTED_TELCO_COLUMNS)).to_csv(path, index=False)


def test_analytics_prefers_cleaned_dataset_and_handles_fallback(
    client, isolated_settings: Settings
) -> None:
    """Before cleaning, require_cleaned=true errors while default falls back to raw; after cleaning, uses cleaned."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_analytics_fixture_csv(raw_file)
    raw_id = client.post("/api/datasets/scan-raw").json()["dataset"]["id"]

    # Strict cleaned mode fails before cleaning
    strict_resp = client.get("/api/analytics/overview?require_cleaned=true")
    assert strict_resp.status_code == 400
    assert strict_resp.json()["error_code"] == "CLEANING_REQUIRED"

    # Default mode falls back safely to raw dataset
    fallback_resp = client.get("/api/analytics/overview")
    assert fallback_resp.status_code == 200
    fb_payload = fallback_resp.json()
    assert fb_payload["context"]["dataset_id"] == raw_id
    assert fb_payload["context"]["fallback_used"] is True
    assert fb_payload["context"]["is_cleaned_dataset"] is False
    assert fb_payload["kpis"]["total_customers"] == 12

    # Clean dataset; analytics should automatically resolve to cleaned dataset even if raw is activated
    clean_resp = client.post("/api/cleaning/run", json={"dataset_id": raw_id})
    assert clean_resp.status_code == 201
    cleaned_id = clean_resp.json()["cleaned_dataset"]["id"]

    client.post(f"/api/datasets/{raw_id}/activate")
    resolved_resp = client.get("/api/analytics/overview")
    assert resolved_resp.status_code == 200
    assert resolved_resp.json()["context"]["dataset_id"] == cleaned_id
    assert resolved_resp.json()["context"]["is_cleaned_dataset"] is True
    assert resolved_resp.json()["context"]["fallback_used"] is False


def test_overview_kpis_and_categorical_eda_accuracy(
    client, isolated_settings: Settings
) -> None:
    """Overview KPIs and categorical breakdowns match exact hand-calculated ground truth."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_analytics_fixture_csv(raw_file)
    client.post("/api/datasets/scan-raw")
    client.post("/api/cleaning/run")

    overview = client.get("/api/analytics/overview").json()
    kpis = overview["kpis"]
    assert kpis["total_customers"] == 12
    assert kpis["churned_customers"] == 5
    assert kpis["retained_customers"] == 7
    assert kpis["churn_rate_pct"] == 41.67
    assert kpis["retention_rate_pct"] == 58.33
    assert kpis["total_monthly_charges"] == 780.0
    assert kpis["avg_monthly_charges"] == 65.0
    assert kpis["churned_monthly_revenue"] == 395.0  # 90 + 100 + 75 + 80 + 50
    assert 99.0 <= kpis["data_quality_score"] <= 100.0

    cat = client.get("/api/analytics/eda/categorical").json()
    assert cat["churn_distribution"]["values"] == [7, 5]
    contract_map = {item["category"]: item for item in cat["by_contract"]["breakdown"]}
    assert contract_map["Month-to-month"]["total_customers"] == 6
    assert contract_map["Month-to-month"]["churned_customers"] == 5
    assert contract_map["Month-to-month"]["churn_rate_pct"] == 83.33
    assert contract_map["One year"]["churn_rate_pct"] == 0.0
    assert contract_map["Two year"]["churn_rate_pct"] == 0.0

    senior_map = {item["category"]: item for item in cat["by_senior_citizen"]["breakdown"]}
    assert senior_map["Senior (1)"]["total_customers"] == 3
    assert senior_map["Senior (1)"]["churn_rate_pct"] == 100.0


def test_distributions_services_correlations_and_filters(
    client, isolated_settings: Settings
) -> None:
    """Distributions, service bundle depth, heatmaps, and filters compute accurately and handle empty filters."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_analytics_fixture_csv(raw_file)
    client.post("/api/datasets/scan-raw")
    client.post("/api/cleaning/run")

    dist = client.get("/api/analytics/eda/distributions").json()
    mc_hist = dist["monthly_charges_distribution"]["histogram"]
    assert sum(mc_hist["total_counts"]) == 12
    assert sum(mc_hist["churned_counts"]) == 5
    assert sum(mc_hist["retained_counts"]) == 7

    mc_boxes = {b["group"]: b for b in dist["monthly_charges_distribution"]["box_plots"]}
    assert mc_boxes["Churned (Yes)"]["median"] == 80.0
    assert mc_boxes["Retained (No)"]["median"] == 55.0

    svc = client.get("/api/analytics/eda/services").json()
    assert len(svc["service_breakdowns"]) == 10
    assert svc["addon_bundle_depth"] is not None

    corr = client.get("/api/analytics/eda/correlations").json()
    pearson = corr["pearson_heatmap"]
    assert len(pearson["z_matrix"]) == len(pearson["x_labels"])
    # Diagonal self-correlations must equal 1.0
    for idx in range(len(pearson["x_labels"])):
        assert pearson["z_matrix"][idx][idx] == 1.0
    assert corr["contract_tenure_heatmap"] is not None

    # Interactive filtering
    filtered = client.get("/api/analytics/overview?contract=Month-to-month").json()
    assert filtered["context"]["total_rows_unfiltered"] == 12
    assert filtered["context"]["total_rows_filtered"] == 6
    assert filtered["kpis"]["churned_customers"] == 5

    # Empty filter result handled gracefully without 500 error
    empty_filter = client.get("/api/analytics/overview?min_tenure=500").json()
    assert empty_filter["context"]["total_rows_filtered"] == 0
    assert empty_filter["kpis"]["total_customers"] == 0
    assert empty_filter["kpis"]["churn_rate_pct"] == 0.0


def test_business_insights_and_consolidated_payload(
    client, isolated_settings: Settings
) -> None:
    """Insights clearly separate statistical findings from recommendations; consolidated endpoint returns all sections."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_analytics_fixture_csv(raw_file)
    client.post("/api/datasets/scan-raw")
    client.post("/api/cleaning/run")

    insights = client.get("/api/analytics/insights").json()
    assert insights["baseline_churn_rate_pct"] == 41.67
    assert insights["total_monthly_revenue_at_risk"] == 395.0
    assert len(insights["statistical_findings"]) >= 4
    assert len(insights["business_recommendations"]) >= 2

    finding_ids = {f["finding_id"] for f in insights["statistical_findings"]}
    for rec in insights["business_recommendations"]:
        assert set(rec["linked_finding_ids"]).issubset(finding_ids)
        assert rec["impacted_customers"] > 0

    assert len(insights["high_risk_segments"]) >= 1
    assert insights["high_risk_segments"][0]["lift_vs_baseline"] > 1.35

    consolidated = client.get("/api/analytics/consolidated").json()
    assert set(consolidated.keys()) == {
        "overview",
        "categorical_eda",
        "distribution_eda",
        "service_eda",
        "correlation_eda",
        "insights",
    }


def test_missing_churn_column_returns_400(client) -> None:
    """Uploading a CSV without a Churn target column returns a clear 400 error on analytics endpoints."""
    csv_bytes = b"customerID,tenure,MonthlyCharges\nA1,10,50.0\nA2,20,60.0\n"
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("no_target.csv", csv_bytes, "text/csv")},
        data={"activate": "true"},
    )
    assert up.status_code == 201
    ds_id = up.json()["dataset"]["id"]

    resp = client.get(f"/api/analytics/overview?dataset_id={ds_id}")
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "MISSING_TARGET_COLUMN"
