"""Phase 1 verification tests: structure, SQLite schema, raw discovery, uploads, and previews."""

from io import BytesIO
from pathlib import Path

import pandas as pd

from app.config import EXPECTED_TELCO_COLUMNS, Settings
from app.services.dataset_loader import compute_sha256


def _build_telco_sample_csv(path: Path) -> None:
    """Write a small 21-column Telco-schema CSV including a blank TotalCharges edge case."""
    rows = [
        [
            "7590-VHVEG", "Female", 0, "Yes", "No", 1, "No", "No phone service",
            "DSL", "No", "Yes", "No", "No", "No", "No", "Month-to-month",
            "Yes", "Electronic check", 29.85, "29.85", "No",
        ],
        [
            "5575-GNVDE", "Male", 0, "No", "No", 34, "Yes", "No",
            "DSL", "Yes", "No", "Yes", "No", "No", "No", "One year",
            "No", "Mailed check", 56.95, "1889.5", "No",
        ],
        [
            "3668-QPYBK", "Male", 0, "No", "No", 0, "Yes", "No",
            "DSL", "Yes", "Yes", "No", "No", "No", "No", "Two year",
            "Yes", "Bank transfer (automatic)", 52.55, " ", "No",
        ],
        [
            "9237-HQITU", "Female", 0, "No", "No", 2, "Yes", "No",
            "Fiber optic", "No", "No", "No", "No", "No", "No", "Month-to-month",
            "Yes", "Electronic check", 70.70, "151.65", "Yes",
        ],
    ]
    df = pd.DataFrame(rows, columns=list(EXPECTED_TELCO_COLUMNS))
    df.to_csv(path, index=False)


def test_health_and_sqlite_schema_initialization(client) -> None:
    """Health endpoint confirms SQLite initialization and all 5 required tables."""
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()

    assert payload["status"] == "ok"
    assert payload["database_connected"] is True
    assert payload["dataset_count"] == 0
    assert payload["active_dataset_id"] is None
    assert payload["raw_dataset_available"] is False
    assert set(payload["tables"]) == {
        "cleaning_runs",
        "datasets",
        "model_runs",
        "reports",
        "validation_runs",
    }


def test_default_status_missing_does_not_fabricate(client) -> None:
    """Missing raw CSV returns available=False rather than synthetic data."""
    response = client.get("/api/datasets/default-status")
    assert response.status_code == 200
    payload = response.json()

    assert payload["available"] is False
    assert payload["dataset"] is None
    assert "WA_Fn-UseC_-Telco-Customer-Churn.csv" in payload["expected_filenames"]


def test_scan_raw_dataset_is_idempotent_and_immutable(client, isolated_settings: Settings) -> None:
    """Scanning data/raw/ registers the Telco CSV once and leaves the raw file untouched."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _build_telco_sample_csv(raw_file)
    original_hash = compute_sha256(raw_file)

    first_scan = client.post("/api/datasets/scan-raw")
    assert first_scan.status_code == 200
    data = first_scan.json()
    assert data["available"] is True
    dataset = data["dataset"]
    assert dataset["source_type"] == "default_raw"
    assert dataset["stage"] == "raw"
    assert dataset["row_count"] == 4
    assert dataset["column_count"] == 21
    assert dataset["is_telco_schema"] is True
    assert dataset["missing_telco_columns"] == []
    assert dataset["is_active"] is True

    # Scanning a second time must not duplicate the DB record
    second_scan = client.post("/api/datasets/scan-raw")
    assert second_scan.status_code == 200
    assert second_scan.json()["dataset"]["id"] == dataset["id"]

    listed = client.get("/api/datasets").json()
    assert listed["total_count"] == 1
    assert listed["active_dataset_id"] == dataset["id"]

    # Raw file remains bit-for-bit identical and preserves raw whitespace values
    assert compute_sha256(raw_file) == original_hash
    preview = client.get(f"/api/datasets/{dataset['id']}/preview?page=1&page_size=10").json()
    assert preview["rows"][2]["TotalCharges"] == " "


def test_upload_csv_and_excel_preview_and_activation(client) -> None:
    """Supports CSV and XLSX uploads, column metadata, paginated preview, and activation."""
    csv_bytes = (
        b"customerID,tenure,MonthlyCharges,Churn\n"
        b"C001,12,45.5,No\n"
        b"C002,3,89.1,Yes\n"
        b"C003,24,60.0,No\n"
    )
    csv_resp = client.post(
        "/api/datasets/upload",
        files={"file": ("custom_churn.csv", csv_bytes, "text/csv")},
        data={"name": "Custom CSV", "activate": "true"},
    )
    assert csv_resp.status_code == 201
    csv_payload = csv_resp.json()
    csv_id = csv_payload["dataset"]["id"]
    assert csv_payload["dataset"]["row_count"] == 3
    assert csv_payload["dataset"]["column_count"] == 4
    assert csv_payload["dataset"]["is_telco_schema"] is False
    assert len(csv_payload["warnings"]) >= 1

    # Upload Excel workbook (.xlsx) without activating immediately
    xlsx_buffer = BytesIO()
    pd.DataFrame(
        {
            "customerID": ["E1", "E2", "E3", "E4", "E5"],
            "MonthlyCharges": [20.0, 30.0, 40.0, 50.0, 60.0],
            "Churn": ["No", "Yes", "No", "No", "Yes"],
        }
    ).to_excel(xlsx_buffer, index=False, engine="openpyxl")
    xlsx_buffer.seek(0)

    xlsx_resp = client.post(
        "/api/datasets/upload",
        files={
            "file": (
                "excel_churn.xlsx",
                xlsx_buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"activate": "false"},
    )
    assert xlsx_resp.status_code == 201
    xlsx_id = xlsx_resp.json()["dataset"]["id"]
    assert xlsx_resp.json()["dataset"]["is_active"] is False

    # Verify paginated preview on Excel dataset
    page_2 = client.get(f"/api/datasets/{xlsx_id}/preview?page=2&page_size=2").json()
    assert page_2["page"] == 2
    assert page_2["total_pages"] == 3
    assert page_2["total_rows"] == 5
    assert [row["customerID"] for row in page_2["rows"]] == ["E3", "E4"]

    # Verify column info endpoint
    cols_resp = client.get(f"/api/datasets/{xlsx_id}/columns")
    assert cols_resp.status_code == 200
    col_names = [col["name"] for col in cols_resp.json()["columns"]]
    assert col_names == ["customerID", "MonthlyCharges", "Churn"]

    # Activate Excel dataset and confirm active switcher updates
    act_resp = client.post(f"/api/datasets/{xlsx_id}/activate")
    assert act_resp.status_code == 200
    assert act_resp.json()["is_active"] is True

    listing = client.get("/api/datasets").json()
    assert listing["active_dataset_id"] == xlsx_id
    assert listing["total_count"] == 2
    assert csv_id != xlsx_id


def test_upload_validation_rejects_invalid_files(client, isolated_settings: Settings) -> None:
    """Rejects unsupported types, empty files, and header-only datasets cleanly."""
    bad_ext = client.post(
        "/api/datasets/upload",
        files={"file": ("notes.txt", b"hello,world\n1,2\n", "text/plain")},
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["error_code"] == "UNSUPPORTED_FILE_TYPE"

    empty_file = client.post(
        "/api/datasets/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_file.status_code == 400
    assert empty_file.json()["error_code"] == "EMPTY_FILE"

    zero_rows = client.post(
        "/api/datasets/upload",
        files={"file": ("headers_only.csv", b"col_a,col_b\n", "text/csv")},
    )
    assert zero_rows.status_code == 400
    assert zero_rows.json()["error_code"] == "ZERO_ROWS"

    # No broken files or database records left behind
    assert list(isolated_settings.uploads_dir.glob("*")) == []
    assert client.get("/api/datasets").json()["total_count"] == 0


def test_dataset_not_found_returns_404(client) -> None:
    """Missing dataset ID returns structured 404."""
    response = client.get("/api/datasets/99999")
    assert response.status_code == 404
    assert response.json()["error_code"] == "DATASET_NOT_FOUND"
