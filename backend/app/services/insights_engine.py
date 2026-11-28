"""Automated statistical Business Insights engine grounded strictly in computed data."""

from __future__ import annotations

from typing import Any

import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu

from app.schemas.analytics import (
    AnalyticsDatasetContext,
    BusinessInsightsResponse,
    BusinessRecommendation,
    HighRiskSegment,
    StatisticalFinding,
)


def _chi_square_p_value(df: pd.DataFrame, feature: str) -> float | None:
    """Compute Pearson chi-square test p-value between a categorical column and Churn_Binary."""
    if feature not in df.columns or df.empty:
        return None
    sub = df[[feature, "Churn_Binary"]].dropna()
    if sub.empty or sub[feature].nunique() < 2 or sub["Churn_Binary"].nunique() < 2:
        return None
    contingency = pd.crosstab(sub[feature].astype(str), sub["Churn_Binary"])
    if contingency.shape[0] < 2 or contingency.shape[1] < 2:
        return None
    _, p_val, _, _ = chi2_contingency(contingency)
    return float(p_val)


def _mannwhitney_p_value(df: pd.DataFrame, numeric_col: str) -> float | None:
    """Compute two-sided Mann-Whitney U p-value comparing Churned vs Retained distributions."""
    if numeric_col not in df.columns or df.empty:
        return None
    ch = df.loc[df["Churn_Binary"] == 1, numeric_col].dropna().astype(float)
    ret = df.loc[df["Churn_Binary"] == 0, numeric_col].dropna().astype(float)
    if len(ch) < 3 or len(ret) < 3:
        return None
    _, p_val = mannwhitneyu(ch, ret, alternative="two-sided")
    return float(p_val)


def _format_p(p_val: float | None) -> float | None:
    if p_val is None:
        return None
    return round(p_val, 6) if p_val >= 1e-6 else 0.0


def generate_business_insights(
    df: pd.DataFrame,
    context: AnalyticsDatasetContext,
) -> BusinessInsightsResponse:
    """Generate statistical findings, high-risk segments, and recommendations strictly from df."""
    if df.empty:
        return BusinessInsightsResponse(
            context=context,
            baseline_churn_rate_pct=0.0,
            total_monthly_revenue_at_risk=0.0,
            statistical_findings=[],
            business_recommendations=[],
            high_risk_segments=[],
        )

    total = len(df)
    churned_count = int((df["Churn_Binary"] == 1).sum())
    baseline_rate = round((churned_count / total) * 100.0, 2)
    has_mc = "MonthlyCharges" in df.columns and df["MonthlyCharges"].notna().any()
    total_rev_at_risk = (
        round(float(df.loc[df["Churn_Binary"] == 1, "MonthlyCharges"].sum()), 2) if has_mc else None
    )

    findings: list[StatisticalFinding] = []
    recommendations: list[BusinessRecommendation] = []
    f_seq = 0
    r_seq = 0

    def add_finding(
        *,
        category: str,
        headline: str,
        metric_summary: str,
        evidence: dict[str, Any],
        statistical_test: str | None = None,
        p_value: float | None = None,
        severity: str = "medium",
    ) -> str:
        nonlocal f_seq
        f_seq += 1
        fid = f"FND-{f_seq:03d}"
        sig = (p_value < 0.05) if p_value is not None else None
        findings.append(
            StatisticalFinding(
                finding_id=fid,
                category=category,
                headline=headline,
                metric_summary=metric_summary,
                evidence=evidence,
                statistical_test=statistical_test,
                p_value=_format_p(p_value),
                is_statistically_significant=sig,
                severity=severity,  # type: ignore[arg-type]
            )
        )
        return fid

    def add_recommendation(
        *,
        priority: str,
        title: str,
        target_segment: str,
        linked_finding_ids: list[str],
        action_plan: str,
        rationale: str,
        impacted_customers: int,
        rev_at_risk: float | None,
    ) -> None:
        nonlocal r_seq
        r_seq += 1
        recommendations.append(
            BusinessRecommendation(
                recommendation_id=f"REC-{r_seq:03d}",
                priority=priority,  # type: ignore[arg-type]
                title=title,
                target_segment=target_segment,
                linked_finding_ids=linked_finding_ids,
                action_plan=action_plan,
                rationale=rationale,
                impacted_customers=int(impacted_customers),
                estimated_monthly_revenue_at_risk=round(rev_at_risk, 2) if rev_at_risk is not None else None,
            )
        )

    # 1. Contract Type Analysis
    if "Contract" in df.columns and df["Contract"].nunique() >= 2:
        p_contract = _chi_square_p_value(df, "Contract")
        grp = df.groupby("Contract").agg(
            total=("Churn_Binary", "count"),
            churned=("Churn_Binary", "sum"),
            rate=("Churn_Binary", "mean"),
        )
        grp["rate_pct"] = (grp["rate"] * 100.0).round(2)
        top_contract = str(grp["rate_pct"].idxmax())
        low_contract = str(grp["rate_pct"].idxmin())
        top_rate = float(grp.loc[top_contract, "rate_pct"])
        low_rate = float(grp.loc[low_contract, "rate_pct"])
        ratio = round(top_rate / low_rate, 2) if low_rate > 0 else None

        f_contract = add_finding(
            category="contract",
            headline=f"'{top_contract}' contracts exhibit the highest churn rate ({top_rate:.2f}%)",
            metric_summary=(
                f"Customers on '{top_contract}' churn at {top_rate:.2f}% "
                f"({int(grp.loc[top_contract, 'churned'])}/{int(grp.loc[top_contract, 'total'])}) "
                f"versus {low_rate:.2f}% on '{low_contract}'"
                + (f" ({ratio:.2f}x relative rate)." if ratio else ".")
            ),
            evidence={
                "highest_churn_contract": top_contract,
                "highest_churn_rate_pct": top_rate,
                "lowest_churn_contract": low_contract,
                "lowest_churn_rate_pct": low_rate,
                "relative_risk_ratio": ratio,
                "baseline_churn_rate_pct": baseline_rate,
            },
            statistical_test="Chi-square test of independence",
            p_value=p_contract,
            severity="high" if top_rate > baseline_rate else "medium",
        )

        if top_rate > baseline_rate:
            seg_df = df[df["Contract"] == top_contract]
            seg_rev = float(seg_df.loc[seg_df["Churn_Binary"] == 1, "MonthlyCharges"].sum()) if has_mc else None
            add_recommendation(
                priority="P1",
                title=f"Incentivize migration from {top_contract} to annual contracts",
                target_segment=f"Contract == {top_contract}",
                linked_finding_ids=[f_contract],
                action_plan=(
                    f"Offer targeted 12-month loyalty discounts, waived upgrade fees, or bundled perks to "
                    f"'{top_contract}' accounts—prioritizing customers approaching high-risk tenure milestones."
                ),
                rationale=(
                    f"'{top_contract}' accounts represent {int(len(seg_df))} customers with a "
                    f"{top_rate:.2f}% churn rate compared to {low_rate:.2f}% on '{low_contract}'."
                ),
                impacted_customers=int(len(seg_df)),
                rev_at_risk=seg_rev,
            )

    # 2. Early-Tenure Churn Cliff
    if "TenureGroup" in df.columns and df["TenureGroup"].nunique() >= 2:
        p_ten = _chi_square_p_value(df, "TenureGroup")
        ten_grp = df.groupby("TenureGroup").agg(
            total=("Churn_Binary", "count"),
            churned=("Churn_Binary", "sum"),
            rate=("Churn_Binary", "mean"),
        )
        ten_grp["rate_pct"] = (ten_grp["rate"] * 100.0).round(2)
        worst_cohort = str(ten_grp["rate_pct"].idxmax())
        best_cohort = str(ten_grp["rate_pct"].idxmin())
        worst_rate = float(ten_grp.loc[worst_cohort, "rate_pct"])
        best_rate = float(ten_grp.loc[best_cohort, "rate_pct"])
        p_mw_ten = _mannwhitney_p_value(df, "tenure")
        ch_med_ten = round(float(df.loc[df["Churn_Binary"] == 1, "tenure"].median()), 1)
        ret_med_ten = round(float(df.loc[df["Churn_Binary"] == 0, "tenure"].median()), 1)

        f_tenure = add_finding(
            category="tenure",
            headline=f"Churn peaks in the '{worst_cohort}' cohort at {worst_rate:.2f}%",
            metric_summary=(
                f"Median tenure for churned customers is {ch_med_ten:.1f} months versus {ret_med_ten:.1f} months "
                f"for retained customers. Cohort '{worst_cohort}' churns at {worst_rate:.2f}% vs {best_rate:.2f}% in '{best_cohort}'."
            ),
            evidence={
                "highest_churn_cohort": worst_cohort,
                "highest_cohort_churn_pct": worst_rate,
                "lowest_churn_cohort": best_cohort,
                "lowest_cohort_churn_pct": best_rate,
                "churned_median_tenure": ch_med_ten,
                "retained_median_tenure": ret_med_ten,
            },
            statistical_test="Chi-square & Mann-Whitney U test",
            p_value=p_mw_ten if p_mw_ten is not None else p_ten,
            severity="high",
        )

        if worst_rate > baseline_rate:
            cohort_df = df[df["TenureGroup"] == worst_cohort]
            cohort_rev = float(cohort_df.loc[cohort_df["Churn_Binary"] == 1, "MonthlyCharges"].sum()) if has_mc else None
            add_recommendation(
                priority="P1",
                title=f"Launch structured onboarding & 90-day check-in for '{worst_cohort}' cohort",
                target_segment=f"TenureGroup == {worst_cohort}",
                linked_finding_ids=[f_tenure],
                action_plan=(
                    "Implement proactive onboarding touchpoints at days 14, 45, and 90, verify billing clarity, "
                    "and resolve early service quality tickets automatically."
                ),
                rationale=(
                    f"Churned customers leave early (median {ch_med_ten:.1f} months vs {ret_med_ten:.1f} months retained), "
                    f"with '{worst_cohort}' accounting for {int(ten_grp.loc[worst_cohort, 'churned'])} churned customers."
                ),
                impacted_customers=int(len(cohort_df)),
                rev_at_risk=cohort_rev,
            )

    # 3. Internet Service & Security/TechSupport Add-on Gap
    if "InternetService" in df.columns and df["InternetService"].nunique() >= 2:
        p_inet = _chi_square_p_value(df, "InternetService")
        inet_grp = df.groupby("InternetService").agg(
            total=("Churn_Binary", "count"),
            churned=("Churn_Binary", "sum"),
            rate=("Churn_Binary", "mean"),
        )
        inet_grp["rate_pct"] = (inet_grp["rate"] * 100.0).round(2)
        top_inet = str(inet_grp["rate_pct"].idxmax())
        top_inet_rate = float(inet_grp.loc[top_inet, "rate_pct"])

        f_inet = add_finding(
            category="internet_service",
            headline=f"'{top_inet}' internet subscribers show {top_inet_rate:.2f}% churn",
            metric_summary=(
                f"'{top_inet}' has {int(inet_grp.loc[top_inet, 'churned'])} churned out of "
                f"{int(inet_grp.loc[top_inet, 'total'])} subscribers ({top_inet_rate:.2f}% vs {baseline_rate:.2f}% baseline)."
            ),
            evidence={
                "segment_rates_pct": {str(k): float(v) for k, v in inet_grp["rate_pct"].items()},
                "top_churn_service": top_inet,
                "top_churn_rate_pct": top_inet_rate,
            },
            statistical_test="Chi-square test of independence",
            p_value=p_inet,
            severity="high" if top_inet_rate > baseline_rate else "medium",
        )

        # Check security / tech support bundle effect among internet users
        inet_users = df[df["InternetService"] != "No"]
        if not inet_users.empty and {"OnlineSecurity", "TechSupport"}.issubset(df.columns):
            no_prot = inet_users[(inet_users["OnlineSecurity"] == "No") & (inet_users["TechSupport"] == "No")]
            has_prot = inet_users[(inet_users["OnlineSecurity"] == "Yes") | (inet_users["TechSupport"] == "Yes")]
            if not no_prot.empty and not has_prot.empty:
                no_prot_rate = round(float(no_prot["Churn_Binary"].mean()) * 100.0, 2)
                has_prot_rate = round(float(has_prot["Churn_Binary"].mean()) * 100.0, 2)
                f_prot = add_finding(
                    category="service_addons",
                    headline=(
                        f"Internet customers without OnlineSecurity or TechSupport churn at {no_prot_rate:.2f}% "
                        f"vs {has_prot_rate:.2f}%"
                    ),
                    metric_summary=(
                        f"Among {len(inet_users)} internet subscribers, the {len(no_prot)} customers lacking both "
                        f"OnlineSecurity and TechSupport churn at {no_prot_rate:.2f}% compared to {has_prot_rate:.2f}% "
                        "for those with at least one support/security add-on."
                    ),
                    evidence={
                        "no_security_or_support_count": int(len(no_prot)),
                        "no_security_or_support_churn_pct": no_prot_rate,
                        "with_security_or_support_count": int(len(has_prot)),
                        "with_security_or_support_churn_pct": has_prot_rate,
                    },
                    statistical_test="Chi-square comparison on internet subscribers",
                    p_value=_chi_square_p_value(inet_users, "OnlineSecurity"),
                    severity="high" if no_prot_rate > has_prot_rate + 10 else "medium",
                )
                if no_prot_rate > has_prot_rate:
                    no_prot_rev = float(no_prot.loc[no_prot["Churn_Binary"] == 1, "MonthlyCharges"].sum()) if has_mc else None
                    add_recommendation(
                        priority="P2",
                        title=f"Bundle OnlineSecurity / TechSupport into {top_inet} plans",
                        target_segment="Internet subscribers without OnlineSecurity & TechSupport",
                        linked_finding_ids=[f_inet, f_prot],
                        action_plan=(
                            f"Include complimentary 3-6 month OnlineSecurity or priority TechSupport trials for "
                            f"unprotected {top_inet} customers and promote value-added bundles."
                        ),
                        rationale=(
                            f"Unprotected internet customers churn at {no_prot_rate:.2f}% compared to {has_prot_rate:.2f}% "
                            "for protected customers."
                        ),
                        impacted_customers=int(len(no_prot)),
                        rev_at_risk=no_prot_rev,
                    )

    # 4. Payment Method Friction
    if "PaymentMethod" in df.columns and df["PaymentMethod"].nunique() >= 2:
        p_pay = _chi_square_p_value(df, "PaymentMethod")
        pay_grp = df.groupby("PaymentMethod").agg(
            total=("Churn_Binary", "count"),
            churned=("Churn_Binary", "sum"),
            rate=("Churn_Binary", "mean"),
        )
        pay_grp["rate_pct"] = (pay_grp["rate"] * 100.0).round(2)
        top_pay = str(pay_grp["rate_pct"].idxmax())
        low_pay = str(pay_grp["rate_pct"].idxmin())
        top_pay_rate = float(pay_grp.loc[top_pay, "rate_pct"])
        low_pay_rate = float(pay_grp.loc[low_pay, "rate_pct"])

        f_pay = add_finding(
            category="payment_method",
            headline=f"'{top_pay}' shows the highest payment-tier churn ({top_pay_rate:.2f}%)",
            metric_summary=(
                f"Customers paying via '{top_pay}' churn at {top_pay_rate:.2f}% "
                f"({int(pay_grp.loc[top_pay, 'churned'])}/{int(pay_grp.loc[top_pay, 'total'])}) "
                f"compared to {low_pay_rate:.2f}% for '{low_pay}'."
            ),
            evidence={
                "payment_rates_pct": {str(k): float(v) for k, v in pay_grp["rate_pct"].items()},
                "highest_churn_method": top_pay,
                "lowest_churn_method": low_pay,
            },
            statistical_test="Chi-square test of independence",
            p_value=p_pay,
            severity="high" if top_pay_rate > baseline_rate + 10 else "medium",
        )

        if top_pay_rate > baseline_rate:
            pay_df = df[df["PaymentMethod"] == top_pay]
            pay_rev = float(pay_df.loc[pay_df["Churn_Binary"] == 1, "MonthlyCharges"].sum()) if has_mc else None
            add_recommendation(
                priority="P2",
                title=f"Encourage auto-pay adoption among '{top_pay}' customers",
                target_segment=f"PaymentMethod == {top_pay}",
                linked_finding_ids=[f_pay],
                action_plan=(
                    "Offer small autopay billing credits or frictionless one-click enrollment to shift manual "
                    f"'{top_pay}' payers onto automatic bank transfer or credit card billing."
                ),
                rationale=(
                    f"'{top_pay}' exhibits {top_pay_rate:.2f}% churn vs {low_pay_rate:.2f}% for '{low_pay}'."
                ),
                impacted_customers=int(len(pay_df)),
                rev_at_risk=pay_rev,
            )

    # 5. Monthly Charges & Pricing Sensitivity
    if has_mc and df["Churn_Binary"].nunique() == 2:
        p_mc = _mannwhitney_p_value(df, "MonthlyCharges")
        ch_mc_med = round(float(df.loc[df["Churn_Binary"] == 1, "MonthlyCharges"].median()), 2)
        ret_mc_med = round(float(df.loc[df["Churn_Binary"] == 0, "MonthlyCharges"].median()), 2)
        ch_mc_mean = round(float(df.loc[df["Churn_Binary"] == 1, "MonthlyCharges"].mean()), 2)
        ret_mc_mean = round(float(df.loc[df["Churn_Binary"] == 0, "MonthlyCharges"].mean()), 2)
        diff = round(ch_mc_med - ret_mc_med, 2)

        f_mc = add_finding(
            category="pricing",
            headline=(
                f"Churned customers pay a higher median monthly bill (${ch_mc_med:.2f} vs ${ret_mc_med:.2f})"
                if diff > 0
                else f"Churned median monthly bill is ${ch_mc_med:.2f} vs ${ret_mc_med:.2f} retained"
            ),
            metric_summary=(
                f"Churned customers average ${ch_mc_mean:.2f}/mo (median ${ch_mc_med:.2f}) compared to "
                f"${ret_mc_mean:.2f}/mo (median ${ret_mc_med:.2f}) for retained customers; "
                f"total monthly revenue at risk is ${total_rev_at_risk:,.2f}."
            ),
            evidence={
                "churned_median_monthly_charges": ch_mc_med,
                "retained_median_monthly_charges": ret_mc_med,
                "churned_mean_monthly_charges": ch_mc_mean,
                "retained_mean_monthly_charges": ret_mc_mean,
                "total_monthly_revenue_at_risk": total_rev_at_risk,
            },
            statistical_test="Mann-Whitney U test",
            p_value=p_mc,
            severity="medium",
        )

        if diff > 0:
            high_bill_churn = df[(df["Churn_Binary"] == 1) & (df["MonthlyCharges"] >= ch_mc_med)]
            high_bill_all = df[df["MonthlyCharges"] >= ch_mc_med]
            add_recommendation(
                priority="P2",
                title="Deploy proactive price-to-value reviews for high-ARPU at-risk accounts",
                target_segment=f"MonthlyCharges >= ${ch_mc_med:.2f}",
                linked_finding_ids=[f_mc],
                action_plan=(
                    "Trigger automated plan right-sizing alerts and value-added bundle reviews for high-monthly-charge "
                    "subscribers before contract renewal or bill-shock events."
                ),
                rationale=(
                    f"Accounts paying >= ${ch_mc_med:.2f}/mo include {len(high_bill_churn)} churned customers, "
                    "representing the bulk of monthly revenue at risk."
                ),
                impacted_customers=int(len(high_bill_all)),
                rev_at_risk=float(high_bill_churn["MonthlyCharges"].sum()),
            )

    # 6. Senior Citizen Segment
    if "SeniorCitizen" in df.columns and df["SeniorCitizen"].nunique() == 2:
        p_sc = _chi_square_p_value(df, "SeniorCitizen")
        sr_df = df[df["SeniorCitizen"] == 1]
        non_sr_df = df[df["SeniorCitizen"] == 0]
        if not sr_df.empty and not non_sr_df.empty:
            sr_rate = round(float(sr_df["Churn_Binary"].mean()) * 100.0, 2)
            non_sr_rate = round(float(non_sr_df["Churn_Binary"].mean()) * 100.0, 2)
            f_sc = add_finding(
                category="demographics",
                headline=f"Senior citizens churn at {sr_rate:.2f}% vs {non_sr_rate:.2f}% for non-seniors",
                metric_summary=(
                    f"SeniorCitizen == 1 ({len(sr_df)} customers, {round(len(sr_df)/total*100, 1)}% of base) "
                    f"has a {sr_rate:.2f}% churn rate compared to {non_sr_rate:.2f}% for non-seniors."
                ),
                evidence={
                    "senior_count": int(len(sr_df)),
                    "senior_churn_rate_pct": sr_rate,
                    "non_senior_count": int(len(non_sr_df)),
                    "non_senior_churn_rate_pct": non_sr_rate,
                },
                statistical_test="Chi-square test of independence",
                p_value=p_sc,
                severity="medium" if sr_rate > baseline_rate else "low",
            )
            if sr_rate > baseline_rate + 5:
                sr_rev = float(sr_df.loc[sr_df["Churn_Binary"] == 1, "MonthlyCharges"].sum()) if has_mc else None
                add_recommendation(
                    priority="P3",
                    title="Provide simplified billing & dedicated support options for senior subscribers",
                    target_segment="SeniorCitizen == 1",
                    linked_finding_ids=[f_sc],
                    action_plan=(
                        "Introduce plain-language billing summaries, optional assisted support, and simplified "
                        "senior loyalty plans."
                    ),
                    rationale=f"Senior customers churn at {sr_rate:.2f}% (+{sr_rate - non_sr_rate:.2f} pp above non-seniors).",
                    impacted_customers=int(len(sr_df)),
                    rev_at_risk=sr_rev,
                )

    # 7. High-Risk Composite Micro-Segments (data-driven discovery)
    high_risk_segments: list[HighRiskSegment] = []
    segment_dims = [c for c in ("Contract", "InternetService", "PaymentMethod", "TenureGroup") if c in df.columns]
    min_support = max(10, int(total * 0.015)) if total >= 200 else max(3, int(total * 0.1))

    if len(segment_dims) >= 2 and baseline_rate > 0:
        from itertools import combinations

        seg_source = df.copy()
        if has_mc:
            seg_source["_churned_mc"] = seg_source["MonthlyCharges"].where(
                seg_source["Churn_Binary"] == 1, 0.0
            )
        seen_keys: set[tuple[tuple[str, str], ...]] = set()
        for dim_count in (2, 3):
            if len(segment_dims) < dim_count:
                continue
            for dims in combinations(segment_dims, dim_count):
                grouped = seg_source.groupby(list(dims), observed=False).agg(
                    customer_count=("Churn_Binary", "count"),
                    churned_count=("Churn_Binary", "sum"),
                    rev_risk=("_churned_mc", "sum") if has_mc else ("Churn_Binary", "sum"),
                )
                for key_vals, row in grouped.iterrows():
                    cnt = int(row["customer_count"])
                    if cnt < min_support:
                        continue
                    ch = int(row["churned_count"])
                    rate = round((ch / cnt) * 100.0, 2)
                    lift = round(rate / baseline_rate, 2)
                    if lift < 1.35:
                        continue
                    vals_tuple = key_vals if isinstance(key_vals, tuple) else (key_vals,)
                    criteria = {str(d): str(v) for d, v in zip(dims, vals_tuple)}
                    canon = tuple(sorted(criteria.items()))
                    if canon in seen_keys:
                        continue
                    seen_keys.add(canon)
                    high_risk_segments.append(
                        HighRiskSegment(
                            segment_name=" + ".join(f"{k}: {v}" for k, v in criteria.items()),
                            criteria=criteria,
                            customer_count=cnt,
                            churned_count=ch,
                            churn_rate_pct=rate,
                            lift_vs_baseline=lift,
                            monthly_revenue_at_risk=round(float(row["rev_risk"]), 2) if has_mc else 0.0,
                        )
                    )

        high_risk_segments.sort(
            key=lambda seg: (seg.churn_rate_pct, seg.customer_count),
            reverse=True,
        )
        high_risk_segments = high_risk_segments[:8]

    return BusinessInsightsResponse(
        context=context,
        baseline_churn_rate_pct=baseline_rate,
        total_monthly_revenue_at_risk=total_rev_at_risk,
        statistical_findings=findings,
        business_recommendations=recommendations,
        high_risk_segments=high_risk_segments,
    )
