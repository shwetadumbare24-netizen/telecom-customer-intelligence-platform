"""PDF and Excel executive report generation powered by real platform analytics and ML outputs."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image as RLImage, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import Settings
from app.db.repository import DatasetRepository, ModelRepository, ReportRepository, ValidationRepository
from app.schemas.report import ReportGenerateRequest, ReportHistoryResponse, ReportMetadata
from app.services.dataset_loader import DatasetError, DatasetLoaderService, sanitize_filename, to_json_safe
from app.services.eda_engine import EdaService, TENURE_LABELS, compute_categorical_section
from app.services.insights_engine import generate_business_insights
from app.services.ml_engine import MlService, PREDICTION_DISCLAIMER
from app.services.validation_engine import validate_dataframe


class ReportGeneratorService:
    """Assembles live dataset, quality, EDA, ML, and insights data into PDF and Excel reports."""

    def __init__(
        self,
        settings: Settings,
        loader: DatasetLoaderService,
        dataset_repo: DatasetRepository,
        validation_repo: ValidationRepository,
        model_repo: ModelRepository,
        report_repo: ReportRepository,
    ) -> None:
        self.settings = settings
        self.loader = loader
        self.dataset_repo = dataset_repo
        self.validation_repo = validation_repo
        self.model_repo = model_repo
        self.report_repo = report_repo
        self.eda_service = EdaService(loader, dataset_repo)
        self.ml_service = MlService(settings, loader, dataset_repo, model_repo)

    def _collect_report_context(self, request: ReportGenerateRequest) -> dict[str, Any]:
        """Collect all real computed analytics, quality, ML, and insights data for reporting."""
        meta, fallback_used, notice = self.eda_service.resolve_analytics_dataset(
            dataset_id=request.dataset_id,
            require_cleaned=False,
        )
        _, raw_df = self.loader.load_dataframe(meta.id)
        context, _, prepared_df, available_filters = self.eda_service.load_prepared(
            dataset_id=meta.id,
            require_cleaned=False,
            filters=None,
        )

        overview = self.eda_service.build_overview_from_df(context, prepared_df)
        categorical = self.eda_service.build_categorical_from_df(context, prepared_df, available_filters)
        distributions = self.eda_service.build_distribution_from_df(context, prepared_df)
        correlations = self.eda_service.build_correlation_from_df(context, prepared_df)
        insights = generate_business_insights(prepared_df, context)

        # Validation run (prefer latest stored run for this dataset, else compute live)
        val_row = self.validation_repo.get_latest_for_dataset(meta.id)
        if val_row is not None:
            val_summary = val_row["summary"]
            val_issues = val_row["issues"]
            val_profiles = val_row["column_profiles"]
        else:
            s_obj, i_list, p_list = validate_dataframe(raw_df, is_telco_schema=meta.is_telco_schema)
            val_summary = s_obj.model_dump()
            val_issues = [i.model_dump() for i in i_list]
            val_profiles = [p.model_dump() for p in p_list]

        # Trained ML models & active model risk summary
        model_rows = self.model_repo.list_runs(dataset_id=None, limit=20)
        active_model_row = None
        if request.model_run_id is not None:
            active_model_row = self.model_repo.get_by_id(request.model_run_id)
            if active_model_row is None:
                raise DatasetError(
                    f"Model run ID {request.model_run_id} was not found.",
                    "MODEL_NOT_FOUND",
                    404,
                )
        else:
            active_model_row = self.model_repo.get_active()

        active_model_summary = (
            self.ml_service._to_trained_summary(active_model_row) if active_model_row else None
        )
        risk_summary = None
        scored_df = raw_df.copy()
        if active_model_row is not None:
            try:
                bundle = self.ml_service.load_model_bundle(active_model_row)
                scored_df = self.ml_service.score_dataframe(raw_df, bundle)
                risk_summary = self.ml_service.get_customer_risk_summary(
                    dataset_id=meta.id,
                    model_run_id=active_model_row["id"],
                    top_n=25,
                )
            except DatasetError:
                risk_summary = None

        tenure_section = compute_categorical_section(
            prepared_df,
            "TenureGroup",
            "Churn by Tenure Cohort",
            ordered_categories=TENURE_LABELS,
        )

        return {
            "meta": meta,
            "context": context,
            "fallback_used": fallback_used,
            "notice": notice,
            "overview": overview,
            "categorical": categorical,
            "distributions": distributions,
            "correlations": correlations,
            "tenure_section": tenure_section,
            "insights": insights,
            "val_summary": val_summary,
            "val_issues": val_issues,
            "val_profiles": val_profiles,
            "model_rows": model_rows,
            "active_model": active_model_summary,
            "risk_summary": risk_summary,
            "scored_df": scored_df,
        }

    # ------------------------------------------------------------------
    # Matplotlib Chart Builders (for PDF Embedding)
    # ------------------------------------------------------------------

    @staticmethod
    def _render_overview_charts_png(ctx_data: dict[str, Any]) -> BytesIO:
        """Render Churn Distribution & Churn Rate by Contract charts into an in-memory PNG."""
        fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.6), dpi=150)
        fig.patch.set_facecolor("#ffffff")

        # 1. Churn Distribution Donut
        donut = ctx_data["overview"].churn_donut
        axes[0].pie(
            donut.values,
            labels=donut.labels,
            autopct="%1.1f%%",
            startangle=90,
            colors=["#10b981", "#f43f5e"],
            wedgeprops={"width": 0.45, "edgecolor": "white"},
            textprops={"fontsize": 9, "color": "#1e293b"},
        )
        axes[0].set_title("Customer Churn Distribution", fontsize=11, fontweight="bold", color="#0f172a")

        # 2. Churn Rate by Contract
        contract_sec = ctx_data["categorical"].by_contract
        if contract_sec and contract_sec.categories:
            bars = axes[1].bar(
                contract_sec.categories,
                contract_sec.churn_rates_pct,
                color=["#f43f5e", "#f59e0b", "#10b981"][: len(contract_sec.categories)],
                width=0.55,
            )
            axes[1].set_title("Churn Rate (%) by Contract Type", fontsize=11, fontweight="bold", color="#0f172a")
            axes[1].set_ylabel("Churn Rate (%)", fontsize=9, color="#334155")
            axes[1].set_ylim(0, max(contract_sec.churn_rates_pct + [10]) * 1.22)
            axes[1].grid(axis="y", linestyle="--", alpha=0.35)
            axes[1].spines["top"].set_visible(False)
            axes[1].spines["right"].set_visible(False)
            for bar, rate in zip(bars, contract_sec.churn_rates_pct):
                axes[1].text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + 1.2,
                    f"{rate:.1f}%",
                    ha="center",
                    va="bottom",
                    fontsize=8.5,
                    fontweight="bold",
                    color="#0f172a",
                )
        else:
            axes[1].text(0.5, 0.5, "Contract column unavailable", ha="center", va="center")

        plt.tight_layout(pad=1.6)
        buf = BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf

    @staticmethod
    def _render_tenure_and_ml_charts_png(ctx_data: dict[str, Any]) -> BytesIO:
        """Render Tenure Cohort churn trend and ML Model ROC-AUC/F1 comparison into PNG."""
        has_models = len(ctx_data["model_rows"]) > 0
        cols = 2 if has_models else 1
        fig, axes = plt.subplots(1, cols, figsize=(9.5 if has_models else 6.0, 3.5), dpi=150)
        if cols == 1:
            axes = [axes]
        fig.patch.set_facecolor("#ffffff")

        # Tenure Cohort Trend
        ten_sec = ctx_data["tenure_section"]
        if ten_sec and ten_sec.categories:
            axes[0].plot(
                ten_sec.categories,
                ten_sec.churn_rates_pct,
                marker="o",
                linewidth=2.4,
                color="#4f46e5",
            )
            axes[0].fill_between(ten_sec.categories, ten_sec.churn_rates_pct, color="#4f46e5", alpha=0.12)
            axes[0].set_title("Churn Rate (%) Across Tenure Cohorts", fontsize=11, fontweight="bold", color="#0f172a")
            axes[0].set_ylabel("Churn Rate (%)", fontsize=9, color="#334155")
            axes[0].grid(axis="y", linestyle="--", alpha=0.35)
            axes[0].spines["top"].set_visible(False)
            axes[0].spines["right"].set_visible(False)
            axes[0].tick_params(axis="x", labelsize=8)

        # ML Model Comparison
        if has_models:
            # Show latest 5 runs grouped cleanly
            recent = ctx_data["model_rows"][:5]
            labels = [f"{r['display_name']}\n(#{r['id']})" for r in recent]
            roc_vals = [r["metrics"].get("roc_auc", 0) for r in recent]
            f1_vals = [r["metrics"].get("f1_score", 0) for r in recent]
            x = range(len(labels))
            width = 0.36
            axes[1].bar([i - width / 2 for i in x], roc_vals, width=width, label="ROC-AUC", color="#4f46e5")
            axes[1].bar([i + width / 2 for i in x], f1_vals, width=width, label="F1-Score", color="#0ea5e9")
            axes[1].set_xticks(list(x))
            axes[1].set_xticklabels(labels, fontsize=7.5)
            axes[1].set_ylim(0, 1.08)
            axes[1].set_title("ML Model Comparison (Hold-Out Test)", fontsize=11, fontweight="bold", color="#0f172a")
            axes[1].legend(fontsize=8, frameon=False)
            axes[1].grid(axis="y", linestyle="--", alpha=0.35)
            axes[1].spines["top"].set_visible(False)
            axes[1].spines["right"].set_visible(False)

        plt.tight_layout(pad=1.6)
        buf = BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return buf

    # ------------------------------------------------------------------
    # PDF Builder (ReportLab)
    # ------------------------------------------------------------------

    def _build_pdf_report(self, ctx_data: dict[str, Any], title: str, output_path: Path) -> None:
        """Assemble a styled multi-section executive PDF report."""
        styles = getSampleStyleSheet()
        h1_style = ParagraphStyle(
            "ExecH1",
            parent=styles["Heading1"],
            fontSize=14,
            leading=18,
            textColor=colors.HexColor("#1e1b4b"),
            spaceBefore=12,
            spaceAfter=6,
        )
        body_style = ParagraphStyle(
            "ExecBody",
            parent=styles["Normal"],
            fontSize=9.2,
            leading=13,
            textColor=colors.HexColor("#334155"),
            spaceAfter=5,
        )
        small_style = ParagraphStyle(
            "ExecSmall",
            parent=styles["Normal"],
            fontSize=8.0,
            leading=11,
            textColor=colors.HexColor("#475569"),
        )

        def _styled_table(rows: list[list[Any]], col_widths: list[float] | None = None) -> Table:
            tbl = Table(rows, colWidths=col_widths, repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312e81")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                        ("FONTSIZE", (0, 1), (-1, -1), 8.0),
                        ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#1e293b")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 6),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            return tbl

        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=letter,
            leftMargin=0.6 * inch,
            rightMargin=0.6 * inch,
            topMargin=0.6 * inch,
            bottomMargin=0.6 * inch,
            title=title,
        )

        meta = ctx_data["meta"]
        kpis = ctx_data["overview"].kpis
        val_summary = ctx_data["val_summary"]
        insights = ctx_data["insights"]
        active_model = ctx_data["active_model"]
        risk_summary = ctx_data["risk_summary"]
        generated_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        story: list[Any] = []

        # Title Header Banner
        banner_tbl = Table(
            [
                [
                    Paragraph(
                        f"<font size=16 color='#ffffff'><b>{title}</b></font><br/>"
                        f"<font size=9 color='#c7d2fe'>Telecom Customer Intelligence Platform • Executive Analytics Report</font>",
                        styles["Normal"],
                    )
                ],
                [
                    Paragraph(
                        f"<font size=8.5 color='#e2e8f0'>Dataset: <b>{meta.name}</b> ({meta.stage.upper()}, {meta.row_count:,} rows × {meta.column_count} cols) "
                        f" | Quality Score: <b>{val_summary.get('data_quality_score', 'N/A')}/100</b> "
                        f" | Active Model: <b>{active_model.display_name if active_model else 'None'}</b> "
                        f" | Generated: {generated_str}</font>",
                        styles["Normal"],
                    )
                ],
            ],
            colWidths=[7.3 * inch],
        )
        banner_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e1b4b")),
                    ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#312e81")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ]
            )
        )
        story.append(banner_tbl)
        story.append(Spacer(1, 12))

        # Section 1: Overview KPIs
        story.append(Paragraph("1. Executive Overview & Revenue Metrics", h1_style))
        kpi_rows = [
            ["Metric", "Observed Value", "Metric", "Observed Value"],
            ["Total Customers", f"{kpis.total_customers:,}", "Churn Rate", f"{kpis.churn_rate_pct:.2f}% ({kpis.churned_customers:,})"],
            ["Retention Rate", f"{kpis.retention_rate_pct:.2f}% ({kpis.retained_customers:,})", "Average Tenure", f"{kpis.avg_tenure_months} months (Median {kpis.median_tenure_months})"],
            ["Total Monthly Revenue", f"${kpis.total_monthly_charges:,.2f}" if kpis.total_monthly_charges is not None else "N/A", "Monthly Revenue at Risk", f"${kpis.churned_monthly_revenue:,.2f} ({kpis.churned_monthly_revenue_pct}%)" if kpis.churned_monthly_revenue is not None else "N/A"],
            ["Avg Monthly Charges", f"${kpis.avg_monthly_charges:,.2f}" if kpis.avg_monthly_charges is not None else "N/A", "Avg Total Charges", f"${kpis.avg_total_charges:,.2f}" if kpis.avg_total_charges is not None else "N/A"],
        ]
        story.append(_styled_table(kpi_rows, col_widths=[1.75 * inch, 1.9 * inch, 1.75 * inch, 1.9 * inch]))
        story.append(Spacer(1, 10))

        # Embedded Charts 1 (Overview)
        img1_buf = self._render_overview_charts_png(ctx_data)
        story.append(RLImage(img1_buf, width=7.1 * inch, height=2.68 * inch))
        story.append(Spacer(1, 8))

        # Section 2: Data Quality & Validation Results
        story.append(Paragraph("2. Data Quality & Validation Results", h1_style))
        sev = val_summary.get("severity_counts", {})
        story.append(
            Paragraph(
                f"Overall Data Quality Score: <b>{val_summary.get('data_quality_score', 'N/A')}/100</b>. "
                f"Missing/Blank Cells: <b>{val_summary.get('total_missing_or_blank_cells', 0):,}</b> "
                f"(Nulls: {val_summary.get('total_null_cells', 0)}, Whitespace Blanks: {val_summary.get('total_blank_whitespace_cells', 0)}). "
                f"Duplicate Rows: <b>{val_summary.get('duplicate_row_count', 0)}</b> | Duplicate IDs: <b>{val_summary.get('duplicate_customer_id_count', 0)}</b>. "
                f"Issues by severity — Critical: {sev.get('critical', 0)}, High: {sev.get('high', 0)}, Medium: {sev.get('medium', 0)}, Low: {sev.get('low', 0)}, Info: {sev.get('info', 0)}.",
                body_style,
            )
        )
        if ctx_data["val_issues"]:
            issue_rows = [["ID", "Severity", "Column", "Affected", "Summary"]]
            for iss in ctx_data["val_issues"][:6]:
                issue_rows.append(
                    [
                        iss["issue_id"],
                        str(iss["severity"]).upper(),
                        iss["column"] or "Dataset",
                        f"{iss['affected_count']:,}",
                        Paragraph(iss["title"], small_style),
                    ]
                )
            story.append(_styled_table(issue_rows, col_widths=[0.7 * inch, 0.8 * inch, 1.15 * inch, 0.8 * inch, 3.85 * inch]))
        story.append(PageBreak())

        # Section 3: EDA Breakdowns
        story.append(Paragraph("3. Exploratory Data Analysis (EDA)", h1_style))
        img2_buf = self._render_tenure_and_ml_charts_png(ctx_data)
        story.append(RLImage(img2_buf, width=7.1 * inch, height=2.6 * inch))
        story.append(Spacer(1, 8))

        eda_rows = [["Dimension", "Segment", "Customers", "Churned", "Churn Rate (%)", "Avg Monthly ($)"]]
        for dim_name, section in (
            ("Contract", ctx_data["categorical"].by_contract),
            ("Internet", ctx_data["categorical"].by_internet_service),
            ("Payment", ctx_data["categorical"].by_payment_method),
        ):
            if section:
                for b in section.breakdown:
                    eda_rows.append(
                        [
                            dim_name,
                            b.category,
                            f"{b.total_customers:,}",
                            f"{b.churned_customers:,}",
                            f"{b.churn_rate_pct:.2f}%",
                            f"${b.avg_monthly_charges:,.2f}" if b.avg_monthly_charges is not None else "N/A",
                        ]
                    )
        story.append(_styled_table(eda_rows, col_widths=[0.95 * inch, 2.05 * inch, 0.95 * inch, 0.9 * inch, 1.15 * inch, 1.3 * inch]))
        story.append(Spacer(1, 10))

        # Section 4: Machine Learning Comparison & Risk Summary
        story.append(Paragraph("4. Machine Learning Evaluation & Risk Analysis", h1_style))
        if ctx_data["model_rows"]:
            ml_rows = [["Run #", "Algorithm", "ROC-AUC", "PR-AUC", "F1-Score", "Recall", "Precision", "Accuracy", "Status"]]
            for m in ctx_data["model_rows"][:8]:
                met = m["metrics"]
                ml_rows.append(
                    [
                        f"#{m['id']}",
                        m["display_name"],
                        f"{met.get('roc_auc', 0):.4f}",
                        f"{met.get('pr_auc', 0):.4f}",
                        f"{met.get('f1_score', 0):.4f}",
                        f"{met.get('recall', 0):.4f}",
                        f"{met.get('precision', 0):.4f}",
                        f"{met.get('accuracy', 0):.4f}",
                        "ACTIVE" if m["is_active"] else "Saved",
                    ]
                )
            story.append(
                _styled_table(
                    ml_rows,
                    col_widths=[0.55 * inch, 1.5 * inch, 0.75 * inch, 0.75 * inch, 0.75 * inch, 0.75 * inch, 0.8 * inch, 0.8 * inch, 0.65 * inch],
                )
            )
            story.append(Spacer(1, 6))
            if risk_summary:
                rd = risk_summary.risk_distribution
                story.append(
                    Paragraph(
                        f"<b>Dataset-Wide Risk Scoring ({risk_summary.display_name} #{risk_summary.model_run_id}):</b> "
                        f"High Risk: <b>{rd.high_count:,}</b> ({rd.high_pct}%) | "
                        f"Medium Risk: <b>{rd.medium_count:,}</b> ({rd.medium_pct}%) | "
                        f"Low Risk: <b>{rd.low_count:,}</b> ({rd.low_pct}%). "
                        f"High-Risk Monthly Revenue Exposure: <b>${(risk_summary.high_risk_monthly_revenue or 0):,.2f}</b>. "
                        f"<i>{PREDICTION_DISCLAIMER}</i>",
                        body_style,
                    )
                )
        else:
            story.append(Paragraph("No ML models have been trained yet for this workspace.", body_style))

        story.append(Spacer(1, 8))

        # Section 5: Business Insights & Recommendations
        story.append(Paragraph("5. Statistical Findings & Strategic Recommendations", h1_style))
        story.append(Paragraph("<b>Observed Statistical Findings:</b>", body_style))
        for f in insights.statistical_findings[:6]:
            story.append(
                Paragraph(
                    f"• <b>[{f.finding_id}] {f.headline}</b> — {f.metric_summary} "
                    f"<i>({f.statistical_test}, p={f.p_value})</i>",
                    small_style,
                )
            )
        story.append(Spacer(1, 6))
        story.append(Paragraph("<b>Prioritized Business Recommendations:</b>", body_style))
        for rec in insights.business_recommendations[:6]:
            rev_str = (
                f"${rec.estimated_monthly_revenue_at_risk:,.2f}/mo at risk"
                if rec.estimated_monthly_revenue_at_risk is not None
                else ""
            )
            story.append(
                Paragraph(
                    f"• <b>[{rec.priority} | {rec.recommendation_id}] {rec.title}</b> "
                    f"(Linked: {', '.join(rec.linked_finding_ids)} | Impacted: {rec.impacted_customers:,} | {rev_str}) — {rec.action_plan}",
                    small_style,
                )
            )

        doc.build(story)

    # ------------------------------------------------------------------
    # Excel Workbook Builder (OpenPyXL)
    # ------------------------------------------------------------------

    @staticmethod
    def _style_sheet_table(ws, start_row: int, headers: list[str], data_rows: list[list[Any]]) -> int:
        """Write a styled table block onto an OpenPyXL worksheet and return next row index."""
        header_fill = PatternFill(start_color="312E81", end_color="312E81", fill_type="solid")
        header_font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
        zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
        thin_border = Border(
            left=Side(style="thin", color="CBD5E1"),
            right=Side(style="thin", color="CBD5E1"),
            top=Side(style="thin", color="CBD5E1"),
            bottom=Side(style="thin", color="CBD5E1"),
        )

        for c_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=start_row, column=c_idx, value=h)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.border = thin_border

        curr_row = start_row + 1
        for r_idx, row_vals in enumerate(data_rows):
            for c_idx, val in enumerate(row_vals, start=1):
                cell = ws.cell(row=curr_row, column=c_idx, value=to_json_safe(val))
                cell.font = Font(name="Calibri", size=10, color="0F172A")
                cell.border = thin_border
                if r_idx % 2 == 1:
                    cell.fill = zebra_fill
            curr_row += 1

        return curr_row

    @staticmethod
    def _autofit_columns(ws, max_width: int = 44) -> None:
        for col in ws.columns:
            col_letter = get_column_letter(col[0].column)
            longest = 0
            for cell in col[:250]:
                val_str = str(cell.value or "")
                if len(val_str) > longest:
                    longest = len(val_str)
            ws.column_dimensions[col_letter].width = min(max_width, max(12, longest + 3))

    def _build_excel_report(
        self,
        ctx_data: dict[str, Any],
        title: str,
        output_path: Path,
        *,
        include_customer_data_sheet: bool = True,
    ) -> None:
        """Create a multi-sheet formatted Excel workbook from real platform data."""
        wb = Workbook()
        title_font = Font(name="Calibri", size=14, bold=True, color="1E1B4B")
        section_font = Font(name="Calibri", size=11, bold=True, color="312E81")

        meta = ctx_data["meta"]
        kpis = ctx_data["overview"].kpis
        val_summary = ctx_data["val_summary"]
        insights = ctx_data["insights"]
        active_model = ctx_data["active_model"]
        risk_summary = ctx_data["risk_summary"]

        # Sheet 1: Executive Summary
        ws_exec = wb.active
        ws_exec.title = "Executive Summary"
        ws_exec["A1"] = title
        ws_exec["A1"].font = title_font
        ws_exec["A2"] = f"Dataset: {meta.name} ({meta.stage}) | Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"

        ws_exec["A4"] = "Overview KPIs"
        ws_exec["A4"].font = section_font
        kpi_rows = [
            ["Total Customers", kpis.total_customers],
            ["Churned Customers", kpis.churned_customers],
            ["Retained Customers", kpis.retained_customers],
            ["Churn Rate (%)", kpis.churn_rate_pct],
            ["Retention Rate (%)", kpis.retention_rate_pct],
            ["Average Tenure (Months)", kpis.avg_tenure_months],
            ["Median Tenure (Months)", kpis.median_tenure_months],
            ["Average Monthly Charges ($)", kpis.avg_monthly_charges],
            ["Total Monthly Charges ($)", kpis.total_monthly_charges],
            ["Churned Monthly Revenue at Risk ($)", kpis.churned_monthly_revenue],
            ["Average Total Charges ($)", kpis.avg_total_charges],
            ["Total Lifetime Charges ($)", kpis.total_lifetime_charges],
            ["Data Quality Score (/100)", val_summary.get("data_quality_score")],
        ]
        next_row = self._style_sheet_table(ws_exec, 5, ["KPI Metric", "Value"], kpi_rows) + 2

        ws_exec.cell(row=next_row, column=1, value="EDA Churn Breakdowns").font = section_font
        eda_rows: list[list[Any]] = []
        for dim_name, sec in (
            ("Contract", ctx_data["categorical"].by_contract),
            ("Internet Service", ctx_data["categorical"].by_internet_service),
            ("Payment Method", ctx_data["categorical"].by_payment_method),
            ("Tenure Cohort", ctx_data["tenure_section"]),
        ):
            if sec:
                for b in sec.breakdown:
                    eda_rows.append(
                        [
                            dim_name,
                            b.category,
                            b.total_customers,
                            b.churned_customers,
                            b.retained_customers,
                            b.churn_rate_pct,
                            b.avg_monthly_charges,
                        ]
                    )
        self._style_sheet_table(
            ws_exec,
            next_row + 1,
            ["Dimension", "Category", "Total", "Churned", "Retained", "Churn Rate (%)", "Avg Monthly ($)"],
            eda_rows,
        )
        ws_exec.freeze_panes = "A6"
        self._autofit_columns(ws_exec)

        # Sheet 2: Data Quality
        ws_val = wb.create_sheet("Data Quality")
        ws_val["A1"] = "Data Validation & Column Quality Profiling"
        ws_val["A1"].font = title_font
        val_rows = [
            [
                iss["issue_id"],
                iss["severity"].upper(),
                iss["category"],
                iss["column"] or "Dataset",
                iss["affected_count"],
                iss["affected_pct"],
                iss["title"],
                iss["recommendation"],
            ]
            for iss in ctx_data["val_issues"]
        ]
        next_row = (
            self._style_sheet_table(
                ws_val,
                3,
                ["Issue ID", "Severity", "Category", "Column", "Affected", "Affected (%)", "Title", "Recommendation"],
                val_rows,
            )
            + 2
        )
        ws_val.cell(row=next_row, column=1, value="Column Profiles").font = section_font
        prof_rows = [
            [
                p["name"],
                p["pandas_dtype"],
                p["semantic_type"],
                p["non_null_count"],
                p["null_count"],
                p["blank_whitespace_count"],
                p["unique_count"],
                p.get("outlier_count", 0),
                p.get("median"),
                p.get("mean"),
            ]
            for p in ctx_data["val_profiles"]
        ]
        self._style_sheet_table(
            ws_val,
            next_row + 1,
            ["Column", "Dtype", "Type", "Non-Null", "Nulls", "Blanks", "Unique", "IQR Outliers", "Median", "Mean"],
            prof_rows,
        )
        self._autofit_columns(ws_val)

        # Sheet 3: ML Models & Risk
        ws_ml = wb.create_sheet("ML Models & Risk")
        ws_ml["A1"] = "Machine Learning Model Comparison & Risk Exposure"
        ws_ml["A1"].font = title_font
        ml_rows = [
            [
                m["id"],
                m["training_batch_id"],
                m["display_name"],
                m["metrics"].get("roc_auc"),
                m["metrics"].get("pr_auc"),
                m["metrics"].get("f1_score"),
                m["metrics"].get("recall"),
                m["metrics"].get("precision"),
                m["metrics"].get("accuracy"),
                "Yes" if m["is_active"] else "No",
                m["created_at"],
            ]
            for m in ctx_data["model_rows"]
        ]
        next_row = (
            self._style_sheet_table(
                ws_ml,
                3,
                ["Run ID", "Batch ID", "Algorithm", "ROC-AUC", "PR-AUC", "F1", "Recall", "Precision", "Accuracy", "Active", "Created At"],
                ml_rows,
            )
            + 2
        )
        if active_model:
            ws_ml.cell(row=next_row, column=1, value=f"Feature Importance ({active_model.display_name} #{active_model.run_id})").font = section_font
            fi_rows = [
                [fi.feature, fi.original_column, round(fi.importance * 100, 2), fi.direction, fi.raw_coefficient]
                for fi in active_model.feature_importance
            ]
            next_row = (
                self._style_sheet_table(
                    ws_ml,
                    next_row + 1,
                    ["Feature", "Raw Column", "Importance (%)", "Direction", "LogReg Coef"],
                    fi_rows,
                )
                + 2
            )
        if risk_summary:
            ws_ml.cell(row=next_row, column=1, value="Top High-Risk Customers").font = section_font
            hr_rows = [
                [
                    c.customer_id,
                    c.contract,
                    c.tenure,
                    c.monthly_charges,
                    c.internet_service,
                    c.payment_method,
                    c.actual_churn,
                    c.churn_probability_pct,
                    c.risk_level,
                ]
                for c in risk_summary.top_high_risk_customers
            ]
            self._style_sheet_table(
                ws_ml,
                next_row + 1,
                ["Customer ID", "Contract", "Tenure", "Monthly ($)", "Internet", "Payment", "Actual Churn", "Pred Prob (%)", "Risk Tier"],
                hr_rows,
            )
        self._autofit_columns(ws_ml)

        # Sheet 4: Business Insights
        ws_ins = wb.create_sheet("Business Insights")
        ws_ins["A1"] = "Statistical Findings, High-Risk Segments & Recommendations"
        ws_ins["A1"].font = title_font
        f_rows = [
            [
                f.finding_id,
                f.category,
                f.severity.upper(),
                f.headline,
                f.metric_summary,
                f.statistical_test,
                f.p_value,
                "Yes" if f.is_statistically_significant else "No",
            ]
            for f in insights.statistical_findings
        ]
        next_row = (
            self._style_sheet_table(
                ws_ins,
                3,
                ["Finding ID", "Category", "Severity", "Headline", "Metric Summary", "Statistical Test", "p-value", "Significant"],
                f_rows,
            )
            + 2
        )
        ws_ins.cell(row=next_row, column=1, value="Prioritized Recommendations").font = section_font
        r_rows = [
            [
                rec.recommendation_id,
                rec.priority,
                rec.title,
                rec.target_segment,
                ", ".join(rec.linked_finding_ids),
                rec.impacted_customers,
                rec.estimated_monthly_revenue_at_risk,
                rec.action_plan,
            ]
            for rec in insights.business_recommendations
        ]
        next_row = (
            self._style_sheet_table(
                ws_ins,
                next_row + 1,
                ["Rec ID", "Priority", "Title", "Target Segment", "Linked Findings", "Impacted", "Rev. at Risk ($)", "Action Plan"],
                r_rows,
            )
            + 2
        )
        ws_ins.cell(row=next_row, column=1, value="High-Risk Composite Segments").font = section_font
        s_rows = [
            [s.segment_name, s.customer_count, s.churned_count, s.churn_rate_pct, s.lift_vs_baseline, s.monthly_revenue_at_risk]
            for s in insights.high_risk_segments
        ]
        self._style_sheet_table(
            ws_ins,
            next_row + 1,
            ["Segment", "Customers", "Churned", "Churn Rate (%)", "Lift vs Baseline", "Monthly Rev at Risk ($)"],
            s_rows,
        )
        self._autofit_columns(ws_ins)

        # Sheet 5: Customer Analytics (Scored Dataset)
        if include_customer_data_sheet:
            ws_data = wb.create_sheet("Customer Analytics")
            export_df = ctx_data["scored_df"].copy()
            if "_churn_prob" in export_df.columns:
                export_df["Predicted_Churn_Prob_Pct"] = (export_df["_churn_prob"] * 100.0).round(2)
                export_df["Predicted_Risk_Level"] = export_df["_risk_level"]
                export_df = export_df.drop(columns=["_churn_prob", "_risk_level"])

            headers = [str(c) for c in export_df.columns]
            ws_data.append(headers)
            header_fill = PatternFill(start_color="312E81", end_color="312E81", fill_type="solid")
            header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
            for cell in ws_data[1]:
                cell.fill = header_fill
                cell.font = header_font
            for row in export_df.itertuples(index=False, name=None):
                ws_data.append([to_json_safe(v) for v in row])
            ws_data.freeze_panes = "A2"
            self._autofit_columns(ws_data, max_width=28)

        wb.save(str(output_path))

    # ------------------------------------------------------------------
    # Public Service Entrypoints
    # ------------------------------------------------------------------

    def generate_report(self, request: ReportGenerateRequest) -> ReportMetadata:
        """Generate a PDF or Excel report, persist it under reports/, and log it in SQLite."""
        ctx_data = self._collect_report_context(request)
        meta = ctx_data["meta"]
        active_model = ctx_data["active_model"]

        self.settings.ensure_directories()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        stem = sanitize_filename(meta.name)
        ext = "pdf" if request.report_type == "pdf" else "xlsx"
        filename = f"{stem}_report_{timestamp}_{uuid4().hex[:6]}.{ext}"
        output_path = (self.settings.reports_dir / filename).resolve()

        resolved_title = (
            request.title.strip()
            if request.title and request.title.strip()
            else f"Telecom Churn Intelligence Report — {meta.name}"
        )

        if request.report_type == "pdf":
            self._build_pdf_report(ctx_data, resolved_title, output_path)
        else:
            self._build_excel_report(
                ctx_data,
                resolved_title,
                output_path,
                include_customer_data_sheet=request.include_customer_data_sheet,
            )

        stored = self.report_repo.create_report(
            dataset_id=meta.id,
            model_run_id=active_model.run_id if active_model else None,
            report_type=request.report_type,
            title=resolved_title,
            file_path=str(output_path),
            file_size_bytes=output_path.stat().st_size,
        )
        return self._to_metadata(stored)

    def list_reports(self, dataset_id: int | None = None, limit: int = 30) -> ReportHistoryResponse:
        rows = self.report_repo.list_reports(dataset_id=dataset_id, limit=limit)
        items = [self._to_metadata(r) for r in rows]
        return ReportHistoryResponse(reports=items, total_count=len(items))

    def get_report_file(self, report_id: int) -> tuple[bytes, str, str]:
        """Validate report path containment and return file bytes, filename, and MIME type."""
        row = self.report_repo.get_by_id(report_id)
        if row is None:
            raise DatasetError(f"Report with ID {report_id} was not found.", "REPORT_NOT_FOUND", 404)

        file_path = Path(row["file_path"]).resolve()
        reports_root = self.settings.reports_dir.resolve()
        if not file_path.is_relative_to(reports_root):
            raise DatasetError("Report file path failed security containment check.", "UNSAFE_REPORT_PATH", 400)
        if not file_path.exists():
            raise DatasetError(f"Report file is missing at '{file_path}'.", "REPORT_FILE_MISSING", 404)

        media_type = (
            "application/pdf"
            if row["report_type"] == "pdf"
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        return file_path.read_bytes(), file_path.name, media_type

    @staticmethod
    def _to_metadata(row: dict[str, Any]) -> ReportMetadata:
        return ReportMetadata(
            id=row["id"],
            dataset_id=row["dataset_id"],
            dataset_name=row.get("dataset_name"),
            model_run_id=row.get("model_run_id"),
            report_type=row["report_type"],
            title=row["title"],
            filename=Path(row["file_path"]).name,
            file_path=row["file_path"],
            file_size_bytes=row["file_size_bytes"],
            created_at=row["created_at"],
        )
