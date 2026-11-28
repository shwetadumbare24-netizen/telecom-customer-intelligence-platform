"""Phase 6 verification tests: PDF & Excel report generation, SQLite history, downloads, and edge cases."""

from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

from app.config import Settings
from tests.test_phase4_ml_customers import _write_ml_fixture_csv


def test_generate_and_download_pdf_and_excel_with_ml_and_validation(
    client, isolated_settings: Settings
) -> None:
    """Generates both PDF and multi-sheet Excel reports from real pipeline outputs and verifies downloads."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_ml_fixture_csv(raw_file, n_rows=60)
    client.post("/api/datasets/scan-raw")
    clean_resp = client.post("/api/cleaning/run")
    cleaned_id = clean_resp.json()["cleaned_dataset"]["id"]
    client.post("/api/validation/run", json={"dataset_id": cleaned_id})
    train_resp = client.post("/api/ml/train", json={"dataset_id": cleaned_id})
    best_model_id = train_resp.json()["best_model_run_id"]

    # 1. Generate & download PDF report
    pdf_meta = client.post(
        "/api/reports/generate",
        json={
            "report_type": "pdf",
            "dataset_id": cleaned_id,
            "title": "Q4 Executive Churn Report",
        },
    )
    assert pdf_meta.status_code == 201, pdf_meta.text
    pdf_data = pdf_meta.json()
    assert pdf_data["report_type"] == "pdf"
    assert pdf_data["model_run_id"] == best_model_id
    assert pdf_data["file_size_bytes"] > 1000
    assert Path(pdf_data["file_path"]).exists()
    assert Path(pdf_data["file_path"]).resolve().is_relative_to(
        isolated_settings.reports_dir.resolve()
    )

    pdf_dl = client.get(f"/api/reports/{pdf_data['id']}/download")
    assert pdf_dl.status_code == 200
    assert pdf_dl.headers["content-type"] == "application/pdf"
    assert pdf_dl.content.startswith(b"%PDF")

    # 2. Generate & download Excel workbook
    xlsx_meta = client.post(
        "/api/reports/generate",
        json={
            "report_type": "excel",
            "dataset_id": cleaned_id,
            "include_customer_data_sheet": True,
        },
    )
    assert xlsx_meta.status_code == 201, xlsx_meta.text
    xlsx_data = xlsx_meta.json()
    assert xlsx_data["report_type"] == "excel"

    xlsx_dl = client.get(f"/api/reports/{xlsx_data['id']}/download")
    assert xlsx_dl.status_code == 200
    assert "spreadsheetml" in xlsx_dl.headers["content-type"]

    wb = load_workbook(BytesIO(xlsx_dl.content))
    assert wb.sheetnames == [
        "Executive Summary",
        "Data Quality",
        "ML Models & Risk",
        "Business Insights",
        "Customer Analytics",
    ]
    ws_data = wb["Customer Analytics"]
    headers = [cell.value for cell in ws_data[1]]
    assert "Predicted_Churn_Prob_Pct" in headers
    assert "Predicted_Risk_Level" in headers
    assert ws_data.max_row == 61  # 1 header + 60 customer rows

    # 3. Verify SQLite reports history
    hist = client.get("/api/reports").json()
    assert hist["total_count"] == 2
    assert {r["report_type"] for r in hist["reports"]} == {"pdf", "excel"}


def test_report_generation_without_trained_model_and_missing_id(
    client, isolated_settings: Settings
) -> None:
    """Reports still succeed gracefully when no ML model has been trained yet; invalid IDs return 404."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_ml_fixture_csv(raw_file, n_rows=30)
    client.post("/api/datasets/scan-raw")

    pdf_resp = client.post("/api/reports/generate", json={"report_type": "pdf"})
    assert pdf_resp.status_code == 201
    assert pdf_resp.json()["model_run_id"] is None

    xlsx_resp = client.post(
        "/api/reports/generate",
        json={"report_type": "excel", "include_customer_data_sheet": False},
    )
    assert xlsx_resp.status_code == 201
    dl = client.get(f"/api/reports/{xlsx_resp.json()['id']}/download")
    wb = load_workbook(BytesIO(dl.content))
    assert "Customer Analytics" not in wb.sheetnames

    assert client.get("/api/reports/99999/download").status_code == 404
