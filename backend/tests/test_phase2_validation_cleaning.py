"""Phase 2 verification tests: validation engine, non-destructive cleaning, SQLite history, and exports."""

from io import BytesIO
from pathlib import Path

import pandas as pd

from app.config import EXPECTED_TELCO_COLUMNS, Settings
from app.services.dataset_loader import compute_sha256


def _write_dirty_telco_csv(path: Path) -> None:
    """Create a synthetic Telco-shaped test CSV containing realistic quality issues."""
    rows = [
        # Valid baseline row
        [
            "1001-AAAA", "Female", 0, "Yes", "No", 12, "Yes", "No",
            "DSL", "Yes", "No", "No", "No", "No", "No", "One year",
            "Yes", "Bank transfer (automatic)", 55.50, "666.00", "No",
        ],
        # tenure == 0 with blank whitespace TotalCharges (like real IBM dataset)
        [
            "1002-BBBB", "Male", 0, "No", "No", 0, "Yes", "No",
            "DSL", "No", "Yes", "No", "No", "No", "No", "Two year",
            "No", "Mailed check", 45.25, " ", "No",
        ],
        # Exact duplicate of row 0
        [
            "1001-AAAA", "Female", 0, "Yes", "No", 12, "Yes", "No",
            "DSL", "Yes", "No", "No", "No", "No", "No", "One year",
            "Yes", "Bank transfer (automatic)", 55.50, "666.00", "No",
        ],
        # Duplicate customerID with altered attributes, mixed case category, and logical conflict
        [
            "1002-BBBB", "female", 0, "yes", "No", 5, "No", "Yes",
            "No", "Yes", "No internet service", "No internet service", "No internet service",
            "No internet service", "No internet service", "Month-to-month",
            "Yes", "Electronic check", 30.00, "150.00", "Yes",
        ],
        # Negative tenure, missing Partner, invalid Churn target
        [
            "1003-CCCC", "Male", 1, None, "Yes", -2, "Yes", "No",
            "Fiber optic", "No", "No", "No", "No", "Yes", "No", "Month-to-month",
            "Yes", "Electronic check", 95.00, "95.00", "Maybe",
        ],
        # Valid row
        [
            "1004-DDDD", "Female", 1, "No", "No", 48, "Yes", "Yes",
            "Fiber optic", "No", "Yes", "Yes", "No", "Yes", "Yes", "Two year",
            "Yes", "Credit card (automatic)", 104.20, "4990.50", "No",
        ],
    ]
    pd.DataFrame(rows, columns=list(EXPECTED_TELCO_COLUMNS)).to_csv(path, index=False)


def test_validation_without_active_dataset_returns_400(client) -> None:
    """Running validation with no active dataset returns structured 400 error."""
    resp = client.post("/api/validation/run")
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "NO_ACTIVE_DATASET"


def test_validation_detects_all_issue_categories_and_stores_history(
    client, isolated_settings: Settings
) -> None:
    """Validation engine catches blanks, type mismatch, duplicates, casing, range/logic, and persists history."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_dirty_telco_csv(raw_file)
    original_hash = compute_sha256(raw_file)

    scan = client.post("/api/datasets/scan-raw")
    assert scan.status_code == 200
    dataset_id = scan.json()["dataset"]["id"]

    val_resp = client.post("/api/validation/run", json={"dataset_id": dataset_id})
    assert val_resp.status_code == 200
    payload = val_resp.json()

    assert payload["dataset_id"] == dataset_id
    assert payload["stage"] == "raw"
    summary = payload["summary"]
    assert summary["total_rows"] == 6
    assert summary["total_columns"] == 21
    assert summary["duplicate_row_count"] == 1
    assert summary["duplicate_customer_id_count"] == 2
    assert summary["total_blank_whitespace_cells"] == 1
    assert summary["total_null_cells"] == 1
    assert 0.0 <= summary["data_quality_score"] < 90.0

    categories = {issue["category"] for issue in payload["issues"]}
    assert {
        "blank_whitespace",
        "data_type",
        "duplicates",
        "missing_values",
        "categorical_consistency",
        "range_and_logic",
    }.issubset(categories)

    # Confirm column profiling reflects raw TotalCharges as object
    tc_profile = next(p for p in payload["column_profiles"] if p["name"] == "TotalCharges")
    assert tc_profile["pandas_dtype"] == "object"
    assert tc_profile["blank_whitespace_count"] == 1

    # Confirm latest & history endpoints
    latest = client.get(f"/api/validation/latest?dataset_id={dataset_id}")
    assert latest.status_code == 200
    assert latest.json()["run_id"] == payload["run_id"]

    history = client.get("/api/validation/history")
    assert history.status_code == 200
    assert history.json()["total_count"] == 1
    assert history.json()["runs"][0]["run_id"] == payload["run_id"]

    # Raw CSV remains untouched
    assert compute_sha256(raw_file) == original_hash


def test_non_destructive_cleaning_improves_quality_and_preserves_raw(
    client, isolated_settings: Settings
) -> None:
    """Cleaning creates a separate cleaned CSV in data/cleaned/, keeps raw untouched, and logs audit diff."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_dirty_telco_csv(raw_file)
    original_hash = compute_sha256(raw_file)

    scan = client.post("/api/datasets/scan-raw")
    raw_id = scan.json()["dataset"]["id"]

    clean_resp = client.post(
        "/api/cleaning/run",
        json={
            "dataset_id": raw_id,
            "options": {
                "total_charges_missing_strategy": "zero_if_tenure_zero_else_median",
                "output_format": "csv",
                "activate_cleaned_dataset": True,
            },
        },
    )
    assert clean_resp.status_code == 201
    result = clean_resp.json()

    cleaned_ds = result["cleaned_dataset"]
    assert cleaned_ds["source_type"] == "cleaned"
    assert cleaned_ds["stage"] == "cleaned"
    assert cleaned_ds["parent_dataset_id"] == raw_id
    assert cleaned_ds["is_active"] is True
    assert Path(cleaned_ds["file_path"]).parent == isolated_settings.cleaned_dir.resolve()
    assert Path(cleaned_ds["file_path"]).exists()

    # Comparison checks
    comp = result["comparison"]
    assert comp["quality_score_delta"] > 0
    assert comp["duplicates_removed"] >= 2
    assert comp["type_fixes_count"] >= 1
    assert comp["after"]["total_missing_or_blank_cells"] == 0
    assert comp["after"]["duplicate_row_count"] == 0
    assert comp["after"]["duplicate_customer_id_count"] == 0

    # Verify cleaned CSV has float TotalCharges and 0.0 for the tenure=0 customer
    cleaned_df = pd.read_csv(cleaned_ds["file_path"])
    assert pd.api.types.is_numeric_dtype(cleaned_df["TotalCharges"])
    row_1002 = cleaned_df.loc[cleaned_df["customerID"] == "1002-BBBB"].iloc[0]
    assert row_1002["TotalCharges"] == 0.0
    assert row_1002["tenure"] == 0

    # Raw CSV must remain bit-for-bit identical
    assert compute_sha256(raw_file) == original_hash

    # Verify cleaning history and single-run fetch
    history = client.get("/api/cleaning/history").json()
    assert history["total_count"] == 1
    run_detail = client.get(f"/api/cleaning/runs/{result['run_id']}")
    assert run_detail.status_code == 200
    assert len(run_detail.json()["actions_taken"]) >= 3


def test_cleaning_download_csv_and_excel_and_outlier_option(
    client, isolated_settings: Settings
) -> None:
    """Supports Excel output, optional IQR capping, and CSV/XLSX download streaming."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    rows = [
        [
            f"ID-{i:03d}", "Female", 0, "Yes", "No", i + 1, "Yes", "No",
            "DSL", "Yes", "Yes", "No", "No", "No", "No", "One year",
            "Yes", "Mailed check", 50.0 + (i if i < 9 else 500.0), str((i + 1) * 50.0), "No",
        ]
        for i in range(10)
    ]
    pd.DataFrame(rows, columns=list(EXPECTED_TELCO_COLUMNS)).to_csv(raw_file, index=False)
    raw_id = client.post("/api/datasets/scan-raw").json()["dataset"]["id"]

    clean_xlsx = client.post(
        "/api/cleaning/run",
        json={
            "dataset_id": raw_id,
            "options": {
                "cap_iqr_outliers": True,
                "output_format": "xlsx",
            },
        },
    )
    assert clean_xlsx.status_code == 201
    cleaned_id = clean_xlsx.json()["cleaned_dataset"]["id"]
    steps = {a["step"] for a in clean_xlsx.json()["actions_taken"]}
    assert "cap_iqr_outliers" in steps

    # Download as CSV and XLSX
    dl_csv = client.get(f"/api/cleaning/datasets/{cleaned_id}/download?format=csv")
    assert dl_csv.status_code == 200
    assert "text/csv" in dl_csv.headers["content-type"]
    assert len(dl_csv.content) > 50

    dl_xlsx = client.get(f"/api/cleaning/datasets/{cleaned_id}/download?format=xlsx")
    assert dl_xlsx.status_code == 200
    df_from_xlsx = pd.read_excel(BytesIO(dl_xlsx.content), engine="openpyxl")
    assert len(df_from_xlsx) == 10


def test_missing_run_ids_return_404(client) -> None:
    """Requesting nonexistent validation or cleaning run IDs returns 404."""
    assert client.get("/api/validation/runs/999").status_code == 404
    assert client.get("/api/cleaning/runs/999").status_code == 404


def test_cleaned_dataset_persists_validation_and_latest_auto_run(
    client, isolated_settings: Settings
) -> None:
    """Cleaning persists post-cleaning validation/profiling, and latest?auto_run=true computes when missing."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_dirty_telco_csv(raw_file)
    raw_id = client.post("/api/datasets/scan-raw").json()["dataset"]["id"]

    # Without auto_run, raw dataset has no validation run yet -> 404
    assert client.get(f"/api/validation/latest?dataset_id={raw_id}").status_code == 404

    # With auto_run=true, it computes, persists, and returns column profiles + issues
    auto_res = client.get(f"/api/validation/latest?dataset_id={raw_id}&auto_run=true")
    assert auto_res.status_code == 200
    assert len(auto_res.json()["column_profiles"]) == 21
    assert len(auto_res.json()["issues"]) >= 1

    # Cleaning also persists post-cleaning validation run automatically
    clean_res = client.post("/api/cleaning/run", json={"dataset_id": raw_id})
    assert clean_res.status_code == 201
    cleaned_id = clean_res.json()["cleaned_dataset"]["id"]

    cleaned_latest = client.get(f"/api/validation/latest?dataset_id={cleaned_id}")
    assert cleaned_latest.status_code == 200
    assert len(cleaned_latest.json()["column_profiles"]) == 21
