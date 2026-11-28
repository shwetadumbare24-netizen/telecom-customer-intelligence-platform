"""Phase 4 verification tests: zero-leakage ML pipeline, training comparison, persistence, predictions, and customer risk."""

from pathlib import Path

import numpy as np
import pandas as pd

from app.config import EXPECTED_TELCO_COLUMNS, Settings
from app.services.ml_engine import classify_risk_level, prepare_ml_dataframe


def _write_ml_fixture_csv(path: Path, n_rows: int = 80) -> None:
    """Create a realistic deterministic Telco fixture with clear churn signal for ML tests."""
    rng = np.random.default_rng(42)
    rows = []
    for idx in range(n_rows):
        is_high_risk = idx < (n_rows // 2)
        if is_high_risk:
            contract = "Month-to-month"
            internet = "Fiber optic"
            payment = "Electronic check"
            tenure = int(rng.integers(1, 14))
            monthly = float(round(rng.uniform(75.0, 105.0), 2))
            sec = "No"
            tech = "No"
            churn = "Yes" if idx % 5 != 0 else "No"
        else:
            contract = "Two year" if idx % 2 == 0 else "One year"
            internet = "DSL" if idx % 3 != 0 else "No"
            payment = "Bank transfer (automatic)" if idx % 2 == 0 else "Credit card (automatic)"
            tenure = int(rng.integers(24, 72))
            monthly = float(round(rng.uniform(20.0, 65.0), 2))
            sec = "Yes" if internet != "No" else "No internet service"
            tech = "Yes" if internet != "No" else "No internet service"
            churn = "No" if idx % 7 != 0 else "Yes"

        total_charges = round(tenure * monthly, 2)
        rows.append(
            [
                f"CUST-{idx:04d}",
                "Female" if idx % 2 == 0 else "Male",
                1 if (is_high_risk and idx % 3 == 0) else 0,
                "No" if is_high_risk else "Yes",
                "No" if is_high_risk else "Yes",
                tenure,
                "Yes",
                "Yes" if is_high_risk else "No",
                internet,
                sec,
                "No" if internet != "No" else "No internet service",
                "No" if internet != "No" else "No internet service",
                tech,
                "Yes" if internet != "No" else "No internet service",
                "No" if internet != "No" else "No internet service",
                contract,
                "Yes" if is_high_risk else "No",
                payment,
                monthly,
                f"{total_charges:.2f}",
                churn,
            ]
        )
    pd.DataFrame(rows, columns=list(EXPECTED_TELCO_COLUMNS)).to_csv(path, index=False)


def test_prepare_ml_dataframe_prevents_target_and_id_leakage() -> None:
    """ID, target, and churn-derived leakage columns are strictly excluded from model features."""
    df = pd.DataFrame(
        {
            "customerID": [f"ID-{i}" for i in range(30)],
            "tenure": list(range(1, 31)),
            "MonthlyCharges": [50.0 + i for i in range(30)],
            "Contract": ["Month-to-month" if i < 15 else "Two year" for i in range(30)],
            "churn_score": [0.9 if i < 15 else 0.1 for i in range(30)],
            "Churn": ["Yes" if i < 15 else "No" for i in range(30)],
        }
    )
    X, y, feature_cols, num_cols, cat_cols = prepare_ml_dataframe(df)
    assert "customerID" not in feature_cols
    assert "Churn" not in feature_cols
    assert "churn_score" not in feature_cols
    assert set(feature_cols) == {"tenure", "MonthlyCharges", "Contract"}
    assert set(num_cols) == {"tenure", "MonthlyCharges"}
    assert cat_cols == ["Contract"]
    assert len(X) == 30 and len(y) == 30


def test_train_compare_persist_and_model_history(
    client, isolated_settings: Settings
) -> None:
    """Trains 3 classifiers, compares metrics, persists artifacts, and records SQLite history."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_ml_fixture_csv(raw_file, n_rows=80)
    client.post("/api/datasets/scan-raw")
    client.post("/api/cleaning/run")

    train_resp = client.post(
        "/api/ml/train",
        json={
            "test_size": 0.25,
            "random_state": 42,
            "algorithms": ["logistic_regression", "random_forest", "gradient_boosting"],
            "class_weight_mode": "balanced",
            "selection_metric": "roc_auc",
        },
    )
    assert train_resp.status_code == 201, train_resp.text
    payload = train_resp.json()

    assert len(payload["models"]) == 3
    best_id = payload["best_model_run_id"]
    batch_id = payload["training_batch_id"]

    for model in payload["models"]:
        assert model["train_samples"] == 60
        assert model["test_samples"] == 20
        cm = model["confusion_matrix"]
        assert cm["tn"] + cm["fp"] + cm["fn"] + cm["tp"] == 20
        assert 0.0 <= model["metrics"]["roc_auc"] <= 1.0
        assert 0.0 <= model["metrics"]["f1_score"] <= 1.0
        assert len(model["roc_curve"]["x"]) >= 2
        assert len(model["pr_curve"]["x"]) >= 2
        assert len(model["feature_importance"]) > 0
        assert len(model["column_importance"]) > 0
        assert Path(model["model_artifact_path"]).exists()
        assert Path(model["model_artifact_path"]).resolve().is_relative_to(
            isolated_settings.models_dir.resolve()
        )
        assert model["is_active"] is (model["run_id"] == best_id)

    # Verify active model, batch comparison, history, and model switching
    active_resp = client.get("/api/ml/models/active")
    assert active_resp.status_code == 200
    assert active_resp.json()["run_id"] == best_id

    comp_resp = client.get(f"/api/ml/comparison/{batch_id}")
    assert comp_resp.status_code == 200
    assert len(comp_resp.json()["models"]) == 3

    hist_resp = client.get("/api/ml/models").json()
    assert hist_resp["total_count"] == 3
    assert hist_resp["active_model_run_id"] == best_id

    other_id = next(m["run_id"] for m in payload["models"] if m["run_id"] != best_id)
    switch_resp = client.post(f"/api/ml/models/{other_id}/activate")
    assert switch_resp.status_code == 200
    assert switch_resp.json()["is_active"] is True
    assert client.get("/api/ml/models/active").json()["run_id"] == other_id


def test_single_bulk_prediction_and_risk_classification(
    client, isolated_settings: Settings
) -> None:
    """Predicts probabilities, risk tiers, and explanations for single and bulk customer inputs."""
    assert classify_risk_level(0.20) == "Low"
    assert classify_risk_level(0.50) == "Medium"
    assert classify_risk_level(0.75) == "High"

    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_ml_fixture_csv(raw_file, n_rows=80)
    client.post("/api/datasets/scan-raw")
    client.post("/api/cleaning/run")
    client.post("/api/ml/train")

    high_risk_customer = {
        "customerID": "NEW-9001",
        "gender": "Female",
        "SeniorCitizen": 1,
        "Partner": "No",
        "Dependents": "No",
        "tenure": 1,
        "PhoneService": "Yes",
        "MultipleLines": "Yes",
        "InternetService": "Fiber optic",
        "OnlineSecurity": "No",
        "OnlineBackup": "No",
        "DeviceProtection": "No",
        "TechSupport": "No",
        "StreamingTV": "Yes",
        "StreamingMovies": "No",
        "Contract": "Month-to-month",
        "PaperlessBilling": "Yes",
        "PaymentMethod": "Electronic check",
        "MonthlyCharges": 95.5,
        "TotalCharges": 95.5,
    }
    low_risk_customer = {
        "customerID": "NEW-9002",
        "gender": "Male",
        "SeniorCitizen": 0,
        "Partner": "Yes",
        "Dependents": "Yes",
        "tenure": 64,
        "PhoneService": "Yes",
        "MultipleLines": "No",
        "InternetService": "DSL",
        "OnlineSecurity": "Yes",
        "OnlineBackup": "Yes",
        "DeviceProtection": "Yes",
        "TechSupport": "Yes",
        "StreamingTV": "No",
        "StreamingMovies": "No",
        "Contract": "Two year",
        "PaperlessBilling": "No",
        "PaymentMethod": "Bank transfer (automatic)",
        "MonthlyCharges": 45.0,
        "TotalCharges": 2880.0,
    }

    p_high = client.post("/api/ml/predict/single", json={"customer": high_risk_customer}).json()
    p_low = client.post("/api/ml/predict/single", json={"customer": low_risk_customer}).json()

    assert p_high["customer_id"] == "NEW-9001"
    assert p_high["churn_probability"] > p_low["churn_probability"]
    assert p_high["risk_level"] in ("Medium", "High")
    assert p_low["risk_level"] == "Low"
    assert "not certainty" in p_high["disclaimer"].lower()
    assert len(p_high["top_factors"]) >= 3

    bulk = client.post(
        "/api/ml/predict/bulk",
        json={"customers": [high_risk_customer, low_risk_customer]},
    )
    assert bulk.status_code == 200
    bulk_data = bulk.json()
    assert bulk_data["total_scored"] == 2
    rd = bulk_data["risk_distribution"]
    assert rd["low_count"] + rd["medium_count"] + rd["high_count"] == 2


def test_customer_risk_summary_and_customer_directory(
    client, isolated_settings: Settings
) -> None:
    """Customer directory works pre-model and enriches with live risk scores post-training."""
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_ml_fixture_csv(raw_file, n_rows=80)
    client.post("/api/datasets/scan-raw")
    client.post("/api/cleaning/run")

    # Before training: customers list & detail work cleanly without prediction
    pre_list = client.get("/api/customers?search=CUST-0001").json()
    assert pre_list["model_available"] is False
    assert pre_list["total_matching"] == 1
    assert pre_list["customers"][0]["risk_level"] is None

    pre_detail = client.get("/api/customers/CUST-0001").json()
    assert pre_detail["prediction"] is None
    assert pre_detail["prediction_notice"] is not None

    # Train models
    client.post("/api/ml/train")

    summary = client.get("/api/ml/risk-summary?top_n=5")
    assert summary.status_code == 200
    s_data = summary.json()
    assert s_data["total_customers"] == 80
    assert len(s_data["top_high_risk_customers"]) == 5
    assert s_data["risk_distribution"]["high_count"] > 0

    post_list = client.get("/api/customers?risk_level=High&page=1&page_size=10").json()
    assert post_list["model_available"] is True
    assert post_list["total_matching"] == s_data["risk_distribution"]["high_count"]
    assert all(c["risk_level"] == "High" for c in post_list["customers"])

    post_detail = client.get("/api/customers/CUST-0001").json()
    assert post_detail["prediction"] is not None
    assert post_detail["cohort_comparison"]["dataset_avg_tenure"] is not None


def test_ml_and_customer_error_handling(client, isolated_settings: Settings) -> None:
    """Rejects missing models, tiny datasets, invalid prediction inputs, and missing customer IDs."""
    # Prediction with no trained model
    no_model = client.post("/api/ml/predict/single", json={"customer": {"tenure": 5}})
    assert no_model.status_code == 400
    assert no_model.json()["error_code"] == "NO_ACTIVE_MODEL"

    # Tiny dataset (< 20 rows) cannot train
    tiny_csv = (
        b"customerID,tenure,MonthlyCharges,Churn\n"
        + b"".join(f"C{i},{i+1},{30+i},{'Yes' if i%2==0 else 'No'}\n".encode() for i in range(10))
    )
    up = client.post("/api/datasets/upload", files={"file": ("tiny.csv", tiny_csv, "text/csv")})
    assert up.status_code == 201
    tiny_train = client.post("/api/ml/train", json={"dataset_id": up.json()["dataset"]["id"]})
    assert tiny_train.status_code == 400
    assert tiny_train.json()["error_code"] == "INSUFFICIENT_TRAINING_ROWS"

    # Train valid model then test invalid prediction & missing IDs
    raw_file = isolated_settings.raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    _write_ml_fixture_csv(raw_file, n_rows=60)
    raw_id = client.post("/api/datasets/scan-raw").json()["dataset"]["id"]
    clean = client.post("/api/cleaning/run", json={"dataset_id": raw_id}).json()["cleaned_dataset"]["id"]
    train_ok = client.post("/api/ml/train", json={"dataset_id": clean})
    assert train_ok.status_code == 201

    bad_neg = client.post("/api/ml/predict/single", json={"customer": {"tenure": -3, "MonthlyCharges": 50}})
    assert bad_neg.status_code == 400
    assert bad_neg.json()["error_code"] == "INVALID_PREDICTION_INPUT"

    bad_keys = client.post("/api/ml/predict/single", json={"customer": {"unknown_col": 123}})
    assert bad_keys.status_code == 400
    assert bad_keys.json()["error_code"] == "INVALID_PREDICTION_INPUT"

    assert client.get("/api/ml/models/9999").status_code == 404
    assert client.get("/api/customers/NONEXISTENT-999").status_code == 404
