"""Customer directory search, filtering, and individual churn risk profile service."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from app.db.repository import DatasetRepository, ModelRepository
from app.schemas.customer import (
    CustomerCohortComparison,
    CustomerDetailResponse,
    CustomerListItem,
    CustomerListResponse,
)
from app.services.dataset_loader import DatasetError, DatasetLoaderService, to_json_safe
from app.services.eda_engine import EdaService
from app.services.ml_engine import MlService
from app.services.validation_engine import find_customer_id_column


class CustomerService:
    """Provides searchable/filterable customer listings and individual customer risk analysis."""

    def __init__(
        self,
        loader: DatasetLoaderService,
        dataset_repo: DatasetRepository,
        model_repo: ModelRepository,
        ml_service: MlService,
    ) -> None:
        self.loader = loader
        self.dataset_repo = dataset_repo
        self.model_repo = model_repo
        self.ml_service = ml_service
        self.eda_service = EdaService(loader, dataset_repo)

    def _try_score(self, df: pd.DataFrame, model_run_id: int | None = None) -> tuple[pd.DataFrame, int | None]:
        """Attach ML churn risk scores if an active/requested model is available and compatible."""
        active_model = (
            self.model_repo.get_by_id(model_run_id)
            if model_run_id is not None
            else self.model_repo.get_active()
        )
        if active_model is None:
            return df.copy(), None

        try:
            bundle = self.ml_service.load_model_bundle(active_model)
            scored = self.ml_service.score_dataframe(df, bundle)
            return scored, int(active_model["id"])
        except DatasetError:
            return df.copy(), None

    def list_customers(
        self,
        *,
        dataset_id: int | None = None,
        search: str | None = None,
        contract: str | None = None,
        internet_service: str | None = None,
        payment_method: str | None = None,
        churn: str | None = None,
        risk_level: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> CustomerListResponse:
        """Search, filter, optionally score, and paginate customers."""
        meta, _, _ = self.eda_service.resolve_analytics_dataset(dataset_id=dataset_id, require_cleaned=False)
        _, raw_df = self.loader.load_dataframe(meta.id)
        scored_df, resolved_model_id = self._try_score(raw_df)

        id_col = find_customer_id_column([str(c) for c in scored_df.columns])
        for num_col in ("tenure", "MonthlyCharges", "TotalCharges", "SeniorCitizen"):
            if num_col in scored_df.columns:
                scored_df[num_col] = pd.to_numeric(
                    scored_df[num_col].replace(r"^\s*$", np.nan, regex=True),
                    errors="coerce",
                )

        mask = pd.Series(True, index=scored_df.index)
        if search and id_col:
            mask &= scored_df[id_col].astype(str).str.contains(search.strip(), case=False, na=False)
        if contract and "Contract" in scored_df.columns:
            mask &= scored_df["Contract"].astype(str).str.strip().str.lower() == contract.strip().lower()
        if internet_service and "InternetService" in scored_df.columns:
            mask &= (
                scored_df["InternetService"].astype(str).str.strip().str.lower()
                == internet_service.strip().lower()
            )
        if payment_method and "PaymentMethod" in scored_df.columns:
            mask &= (
                scored_df["PaymentMethod"].astype(str).str.strip().str.lower() == payment_method.strip().lower()
            )
        if churn and "Churn" in scored_df.columns:
            mask &= scored_df["Churn"].astype(str).str.strip().str.lower() == churn.strip().lower()
        if risk_level and "_risk_level" in scored_df.columns:
            mask &= scored_df["_risk_level"].astype(str).str.lower() == risk_level.strip().lower()

        filtered = scored_df.loc[mask]
        if "_churn_prob" in filtered.columns:
            filtered = filtered.sort_values("_churn_prob", ascending=False)

        total_matching = int(len(filtered))
        total_pages = max(1, math.ceil(total_matching / page_size))
        safe_page = min(max(1, page), total_pages)
        start = (safe_page - 1) * page_size
        page_df = filtered.iloc[start : start + page_size]

        items: list[CustomerListItem] = []
        for idx, row in page_df.iterrows():
            cid = str(row[id_col]) if id_col else f"ROW-{idx}"
            items.append(
                CustomerListItem(
                    customer_id=cid,
                    gender=to_json_safe(row.get("gender")),
                    senior_citizen=int(row["SeniorCitizen"]) if pd.notna(row.get("SeniorCitizen")) else None,
                    tenure=to_json_safe(row.get("tenure")),
                    contract=to_json_safe(row.get("Contract")),
                    internet_service=to_json_safe(row.get("InternetService")),
                    payment_method=to_json_safe(row.get("PaymentMethod")),
                    monthly_charges=to_json_safe(row.get("MonthlyCharges")),
                    total_charges=to_json_safe(row.get("TotalCharges")),
                    actual_churn=to_json_safe(row.get("Churn")),
                    churn_probability_pct=(
                        round(float(row["_churn_prob"] * 100.0), 2)
                        if "_churn_prob" in row and pd.notna(row["_churn_prob"])
                        else None
                    ),
                    risk_level=row.get("_risk_level") if "_risk_level" in row else None,
                )
            )

        return CustomerListResponse(
            dataset_id=meta.id,
            dataset_name=meta.name,
            model_run_id=resolved_model_id,
            model_available=resolved_model_id is not None,
            page=safe_page,
            page_size=page_size,
            total_matching=total_matching,
            total_pages=total_pages,
            customers=items,
        )

    def get_customer_detail(
        self,
        customer_id: str,
        *,
        dataset_id: int | None = None,
        model_run_id: int | None = None,
    ) -> CustomerDetailResponse:
        """Fetch an individual customer profile, dataset comparison, and live ML churn risk."""
        meta, _, _ = self.eda_service.resolve_analytics_dataset(dataset_id=dataset_id, require_cleaned=False)
        _, raw_df = self.loader.load_dataframe(meta.id)

        id_col = find_customer_id_column([str(c) for c in raw_df.columns])
        if id_col is None:
            raise DatasetError(
                "Dataset does not contain a customer identifier column.",
                "MISSING_CUSTOMER_ID_COLUMN",
                400,
            )

        matches = raw_df[raw_df[id_col].astype(str).str.strip() == customer_id.strip()]
        if matches.empty:
            raise DatasetError(
                f"Customer '{customer_id}' was not found in dataset '{meta.name}'.",
                "CUSTOMER_NOT_FOUND",
                404,
            )

        record = {str(k): to_json_safe(v) for k, v in matches.iloc[0].to_dict().items()}

        # Compute dataset averages safely for comparison
        df_num = raw_df.copy()
        for col in ("tenure", "MonthlyCharges", "TotalCharges"):
            if col in df_num.columns:
                df_num[col] = pd.to_numeric(
                    df_num[col].replace(r"^\s*$", np.nan, regex=True), errors="coerce"
                )

        def _num_val(val: Any) -> float | None:
            if val is None or (isinstance(val, str) and val.strip() == ""):
                return None
            try:
                return round(float(val), 2)
            except (TypeError, ValueError):
                return None

        comparison = CustomerCohortComparison(
            customer_tenure=_num_val(record.get("tenure")),
            dataset_avg_tenure=round(float(df_num["tenure"].mean()), 2) if "tenure" in df_num else None,
            customer_monthly_charges=_num_val(record.get("MonthlyCharges")),
            dataset_avg_monthly_charges=(
                round(float(df_num["MonthlyCharges"].mean()), 2) if "MonthlyCharges" in df_num else None
            ),
            customer_total_charges=_num_val(record.get("TotalCharges")),
            dataset_avg_total_charges=(
                round(float(df_num["TotalCharges"].mean()), 2) if "TotalCharges" in df_num else None
            ),
        )

        # Attach live ML prediction if a model is trained
        prediction = None
        notice = None
        try:
            prediction = self.ml_service.predict_single(record, model_run_id=model_run_id)
        except DatasetError as exc:
            notice = exc.message

        return CustomerDetailResponse(
            dataset_id=meta.id,
            dataset_name=meta.name,
            customer_id=str(record[id_col]),
            profile=record,
            cohort_comparison=comparison,
            prediction=prediction,
            prediction_notice=notice,
        )
