# Telecom Customer Intelligence Platform

An end-to-end enterprise Data Science & Customer Churn Analytics platform built with **FastAPI**, **Pandas/NumPy**, **Scikit-learn**, **SQLite**, **React (JSX + Vite + Tailwind CSS)**, and **Plotly.js**.

> **Status:** Complete (Phases 1–6: Full-Stack Enterprise Analytics Platform with PDF & Excel Executive Reporting)

---
## Live Demo

- **Frontend:** https://telecom-customer-intelligence-platf.vercel.app
- **Backend API:** https://telecom-customer-intelligence-platform-1.onrender.com
- **API Documentation (Swagger):** https://telecom-customer-intelligence-platform-1.onrender.com/docs


## Project Screenshots

### Executive Dashboard

<p align="center">
  <img src="https://github.com/shwetadumbare24-netizen/telecom-customer-intelligence-platform/blob/main/screenshots/dashboard.PNG?raw=true" alt="Executive Dashboard" width="100%">
</p>

## Project Structure

```text
telecom-intelligence-platform/
├── backend/
│   ├── app/
│   │   ├── db/            # SQLite initialization & data access repository
│   │   ├── routers/       # FastAPI REST endpoints
│   │   ├── schemas/       # Pydantic request/response contracts
│   │   ├── services/      # Dataset loader & domain analytics engines
│   │   ├── config.py      # Central configuration & path settings
│   │   └── main.py        # FastAPI application entrypoint
│   ├── data/
│   │   ├── raw/           # Immutable raw datasets (place IBM Telco CSV here)
│   │   ├── uploads/       # User-uploaded CSV/Excel datasets
│   │   └── cleaned/       # Non-destructive cleaned outputs (Phase 2+)
│   ├── models/            # Persisted ML pipelines (Phase 4+)
│   ├── reports/           # Generated PDF & Excel exports (Phase 6)
│   ├── tests/             # Pytest suite
│   └── requirements.txt
└── frontend/              # React (JSX) + Vite + Tailwind + Plotly.js (Phase 5)
```

---

## Dataset Setup (IBM Telco Customer Churn)

1. Download the IBM Telco Customer Churn CSV (`WA_Fn-UseC_-Telco-Customer-Churn.csv`, ~7,043 rows × 21 columns).
2. Place it inside:
   ```text
   backend/data/raw/WA_Fn-UseC_-Telco-Customer-Churn.csv
   ```
3. Raw files in `backend/data/raw/` are **never modified**. You can also upload CSV or Excel (`.xlsx`, `.xls`) datasets via the API (`/api/datasets/upload`).

---

## Backend Setup & Run (Phase 1)

From `telecom-intelligence-platform/backend`:

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start FastAPI development server
uvicorn app.main:app --reload --port 8000
```

- API Health Check: `http://127.0.0.1:8000/api/health`
- Interactive Swagger Docs: `http://127.0.0.1:8000/docs`

### Run Backend Tests

```powershell
pytest -v
```

---

## Phase 2 API Endpoints (Validation & Cleaning)

### Data Validation Engine
- `POST /api/validation/run` — Run full validation & column profiling (`{ "dataset_id": null }` uses active dataset). Checks missing/whitespace values, exact & customer ID duplicates, Telco schema alignment, numeric-as-text dtypes, category consistency, IQR outliers, range/logical rules, and computes a `0–100` Data Quality Score.
- `GET /api/validation/latest?dataset_id=...` — Retrieve the latest persisted validation run.
- `GET /api/validation/history?dataset_id=...&limit=20` — List validation run history from SQLite.
- `GET /api/validation/runs/{run_id}` — Fetch a specific validation run.

### Non-Destructive Data Cleaning
- `POST /api/cleaning/run` — Clean the specified or active dataset using configurable `CleaningOptions` (`total_charges_missing_strategy`, `remove_duplicate_rows`, `remove_duplicate_customer_ids`, `normalize_categories`, `cap_iqr_outliers`, `output_format`). Writes a separate output file into `backend/data/cleaned/` without altering `backend/data/raw/`, records a before/after comparison, and stores an audit trail in SQLite.
- `GET /api/cleaning/history?dataset_id=...&limit=20` — List cleaning run history.
- `GET /api/cleaning/runs/{run_id}` — Fetch a specific cleaning audit record.
- `GET /api/cleaning/datasets/{dataset_id}/download?format=csv|xlsx` — Download cleaned dataset as CSV or Excel.

---

## Phase 3 API Endpoints (Overview KPIs, EDA & Business Insights)

All Phase 3 endpoints automatically prefer the active/latest **cleaned** dataset (falling back safely to raw with an explicit notice unless `require_cleaned=true` is passed) and accept optional interactive filter parameters (`contract`, `internet_service`, `payment_method`, `senior_citizen`, `gender`, `churn`, `min_tenure`, `max_tenure`, `min_monthly_charges`, `max_monthly_charges`, `dataset_id`, `require_cleaned`).

- `GET /api/analytics/overview` — Executive KPIs (customers, churn/retention rates, average/median tenure, monthly & total charges, monthly revenue at risk, service adoption shares, data quality score) + summary donut and contract/tenure charts.
- `GET /api/analytics/eda/categorical` — Churn breakdowns by Contract, InternetService, PaymentMethod, SeniorCitizen, Gender, Partner, Dependents, PaperlessBilling + available filter options.
- `GET /api/analytics/eda/distributions` — Tenure cohorts plus Plotly-ready histogram bins and box-plot summaries (`min`, `Q1`, `median`, `mean`, `Q3`, `max`, fences, outliers) for `tenure`, `MonthlyCharges`, and `TotalCharges`.
- `GET /api/analytics/eda/services` — Churn breakdowns across all telecom services and Internet Add-on Bundle Depth (`0–6` add-ons).
- `GET /api/analytics/eda/correlations` — Pearson & Spearman numeric correlation heatmaps, Churn correlation rankings, and `Contract × Tenure Cohort` 2D churn-rate heatmap.
- `GET /api/analytics/insights` — Automated statistical findings (with Chi-square / Mann-Whitney U p-values) clearly separated from prioritized business recommendations and discovered high-risk segments.
- `GET /api/analytics/consolidated` — Unified dashboard payload combining overview, all EDA sections, and business insights in one call.

---

## Phase 4 API Endpoints (Machine Learning & Customer Risk Analysis)

### ML Pipeline Overview & Leakage Prevention
- **Target**: `Churn` (`Yes` → `1`, `No` → `0`).
- **Leakage Guards**: `customerID` and target/derived columns are excluded prior to splitting. `train_test_split(..., stratify=y)` executes **before** fitting the Scikit-learn `ColumnTransformer` (`SimpleImputer` + `StandardScaler` for numeric features, `SimpleImputer` + `OneHotEncoder(handle_unknown="ignore")` for categorical features).
- **Class Imbalance Handling**: `class_weight="balanced"` (Logistic Regression), `class_weight="balanced_subsample"` (Random Forest), and `compute_sample_weight("balanced", y_train)` (Gradient Boosting) computed strictly on `y_train`.
- **Model Evaluation & Selection**: Computes `accuracy`, `precision`, `recall`, `f1_score`, `roc_auc`, `pr_auc`, confusion matrix, classification report, ROC curve coordinates, and Precision-Recall curve coordinates on the hold-out test set. Best model selection defaults to **`roc_auc`** (ranking churn probabilities effectively under class imbalance), with `f1_score`, `recall`, or `composite` (`0.6 × ROC-AUC + 0.4 × F1`) selectable.
- **Risk Thresholds**: `Low` (`< 35%`), `Medium` (`35% – 64.99%`), `High` (`>= 65%`). Predictions are probabilistic risk estimates, not certainties.
- **Persistence**: Trained pipelines are saved via `joblib` under `backend/models/` and metadata/metrics are stored in SQLite `model_runs`.

### ML Endpoints
- `POST /api/ml/train` — Train & compare `logistic_regression`, `random_forest`, and `gradient_boosting`.
  ```json
  {
    "test_size": 0.2,
    "random_state": 42,
    "algorithms": ["logistic_regression", "random_forest", "gradient_boosting"],
    "class_weight_mode": "balanced",
    "selection_metric": "roc_auc"
  }
  ```
- `GET /api/ml/models` — List trained model run history.
- `GET /api/ml/models/active` — Retrieve active model evaluation metrics, confusion matrix, and curves.
- `GET /api/ml/models/{run_id}` — Retrieve details for a specific model run.
- `POST /api/ml/models/{run_id}/activate` — Switch the active scoring model.
- `GET /api/ml/comparison/{batch_id}` — Side-by-side comparison for a training batch.
- `GET /api/ml/feature-importance` & `GET /api/ml/models/{run_id}/feature-importance` — Feature & column-level importance.
- `POST /api/ml/predict/single` — Predict churn probability, risk level, and top local contributing factors for one customer:
  ```json
  {
    "customer": {
      "gender": "Female",
      "SeniorCitizen": 0,
      "Partner": "No",
      "Dependents": "No",
      "tenure": 2,
      "PhoneService": "Yes",
      "MultipleLines": "No",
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
      "MonthlyCharges": 85.5,
      "TotalCharges": 171.0
    }
  }
  ```
- `POST /api/ml/predict/bulk` — Score up to 1,000 customer records in a single call.
- `GET /api/ml/risk-summary` — Score the active dataset and summarize Low/Medium/High risk counts, revenue exposure, and top high-risk customers.

### Customer Analysis Endpoints
- `GET /api/customers` — Search by `customerID` and filter by `contract`, `internet_service`, `payment_method`, `churn`, and `risk_level` (`Low`/`Medium`/`High` when a model is active).
- `GET /api/customers/{customer_id}` — Individual customer profile, dataset average comparison, and live ML churn prediction.

---

## Frontend Setup & Run (Phase 5)

From `telecom-intelligence-platform/frontend`:

```powershell
# 1. Install dependencies
npm install

# 2. Start Vite development server (proxies /api -> http://127.0.0.1:8000)
npm run dev

# 3. Production build check
npm run build
```

Open `http://localhost:5173` while the FastAPI backend is running on port `8000`. Optionally set `VITE_API_BASE_URL` if hosting frontend and backend on separate origins.

### Frontend Pages
- `/` — Executive Overview (KPIs, churn donut, contract & tenure charts, high-risk summary, top insights)
- `/datasets` — Data Management (upload CSV/Excel, scan raw folder, dataset switcher, column schema, row preview)
- `/quality` — Data Quality & Cleaning (validation issues, column profiles, configurable cleaning, before/after comparison, CSV/Excel download)
- `/eda` — Exploratory Data Analysis (interactive cohort filters, categorical, histograms, box plots, services & add-ons, Pearson/Spearman & 2D risk heatmaps)
- `/ml` — Machine Learning Workbench (train & compare Logistic Regression, Random Forest, Gradient Boosting; ROC/PR curves, confusion matrix, feature importance, model activation)
- `/customers` — Customer Explorer (search, filter by risk tier/contract/churn, individual profile & risk drivers)
- `/predict` — Churn Prediction Studio (single customer form + probability gauge + bulk CSV/JSON scoring)
- `/insights` — Business Insights (high-risk segments, statistical findings vs. linked recommendations, revenue exposure)
- `/reports` — Reports & Exports (generate and download executive PDF reports & multi-sheet Excel workbooks, inspect persisted report history)

---

## Phase 6 API Endpoints (PDF & Excel Reports)

- `POST /api/reports/generate` — Generate a `pdf` or `excel` report (`{ "report_type": "pdf" | "excel", "dataset_id": null, "model_run_id": null, "title": null, "include_customer_data_sheet": true }`), save under `backend/reports/`, and log metadata in SQLite `reports`.
- `GET /api/reports` — List generated report history.
- `GET /api/reports/{report_id}/download` — Download a generated PDF or `.xlsx` workbook.
