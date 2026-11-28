import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  DollarSign,
  ShieldCheck,
  TrendingDown,
  UserCheck,
  Users,
} from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import KpiCard from '../components/common/KpiCard'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner } from '../components/common/FeedbackStates'
import { PriorityBadge, RiskBadge, StageBadge } from '../components/common/Badges'
import ReportExportButtons from '../components/common/ReportExportButtons'
import { CategoricalChurnBarChart, ChurnDonutChart } from '../components/charts/ChurnCharts'
import { formatCurrency, formatNumber, formatPercent } from '../utils/formatters'

export default function OverviewPage() {
  const { activeDataset, activeModel } = usePlatform()
  const [overview, setOverview] = useState(null)
  const [insights, setInsights] = useState(null)
  const [riskSummary, setRiskSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [exportSuccess, setExportSuccess] = useState(null)

  useEffect(() => {
    let cancelled = false
    async function load() {
      if (!activeDataset) {
        setLoading(false)
        return
      }
      setLoading(true)
      setError(null)
      try {
        const [ovRes, insRes] = await Promise.all([
          apiClient.getOverview(),
          apiClient.getBusinessInsights(),
        ])
        if (cancelled) return
        setOverview(ovRes)
        setInsights(insRes)

        if (activeModel) {
          try {
            const riskRes = await apiClient.getCustomerRiskSummary({ top_n: 5 })
            if (!cancelled) setRiskSummary(riskRes)
          } catch {
            if (!cancelled) setRiskSummary(null)
          }
        } else {
          setRiskSummary(null)
        }
      } catch (err) {
        if (!cancelled) setError(extractApiError(err, 'Failed to load overview analytics.'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [activeDataset?.id, activeModel?.run_id])

  const kpis = overview?.kpis
  const context = overview?.context

  return (
    <div className="space-y-6">
      <PageHeader
        title="Executive Overview"
        subtitle="Real-time customer retention metrics, revenue exposure, churn distribution, and model-driven risk signals."
        badge={context ? <StageBadge stage={context.stage} /> : null}
        actions={
          <div className="flex items-center gap-2 flex-wrap">
            <ReportExportButtons
              onSuccess={(msg) => setExportSuccess(msg)}
              onError={(msg) => setError(msg)}
            />
            <Link
              to="/eda"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
            >
              Explore EDA <ArrowRight className="h-3.5 w-3.5" />
            </Link>
            <Link
              to="/predict"
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 shadow-xs"
            >
              Predict Churn
            </Link>
          </div>
        }
      />

      {exportSuccess && <AlertBanner variant="success" message={exportSuccess} />}
      {context?.notice && (
        <AlertBanner variant={context.fallback_used ? 'warning' : 'info'} message={context.notice} />
      )}
      {error && <AlertBanner variant="error" title="Analytics Error" message={error} />}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
        <KpiCard
          title="Total Customers"
          value={formatNumber(kpis?.total_customers)}
          subtitle={`Active dataset: ${context?.dataset_name || '—'}`}
          icon={Users}
          accent="indigo"
          loading={loading}
        />
        <KpiCard
          title="Churned Customers"
          value={kpis ? `${formatNumber(kpis.churned_customers)} (${formatPercent(kpis.churn_rate_pct)})` : '—'}
          subtitle="Observed Churn == Yes"
          icon={TrendingDown}
          accent="rose"
          loading={loading}
        />
        <KpiCard
          title="Retained Customers"
          value={kpis ? `${formatNumber(kpis.retained_customers)} (${formatPercent(kpis.retention_rate_pct)})` : '—'}
          subtitle="Observed Churn == No"
          icon={UserCheck}
          accent="emerald"
          loading={loading}
        />
        <KpiCard
          title="Average Tenure"
          value={kpis?.avg_tenure_months !== null && kpis?.avg_tenure_months !== undefined ? `${kpis.avg_tenure_months} mo` : '—'}
          subtitle={kpis?.median_tenure_months !== null ? `Median tenure: ${kpis?.median_tenure_months} months` : ''}
          icon={Clock}
          accent="sky"
          loading={loading}
        />
        <KpiCard
          title="Monthly Revenue & At-Risk"
          value={formatCurrency(kpis?.total_monthly_charges, 0)}
          subtitle={
            kpis?.churned_monthly_revenue !== null
              ? `At risk: ${formatCurrency(kpis?.churned_monthly_revenue, 0)} (${formatPercent(kpis?.churned_monthly_revenue_pct)})`
              : ''
          }
          icon={DollarSign}
          accent="amber"
          loading={loading}
        />
        <KpiCard
          title="Data Quality Score"
          value={
            kpis?.data_quality_score !== null && kpis?.data_quality_score !== undefined
              ? `${kpis.data_quality_score.toFixed(1)} / 100`
              : 'Not validated'
          }
          subtitle={`Avg Monthly Bill: ${formatCurrency(kpis?.avg_monthly_charges)}`}
          icon={ShieldCheck}
          accent="emerald"
          loading={loading}
        />
      </div>

      {/* Primary Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <ChartCard
          title="Churn Distribution"
          subtitle="Share of retained vs. churned customer accounts"
          loading={loading}
          empty={!overview?.churn_donut}
          className="lg:col-span-4"
        >
          <ChurnDonutChart pieData={overview?.churn_donut} height={310} />
        </ChartCard>

        <ChartCard
          title="Churn by Contract Type"
          subtitle="Customer volume and churn rate across contract terms"
          loading={loading}
          empty={!overview?.contract_summary}
          className="lg:col-span-8"
        >
          <CategoricalChurnBarChart section={overview?.contract_summary} height={310} />
        </ChartCard>
      </div>

      {/* Tenure & Risk Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <ChartCard
          title="Tenure Cohort Churn Trend"
          subtitle="Retention improves steadily as customer tenure increases"
          loading={loading}
          empty={!overview?.tenure_cohort_summary}
          className="lg:col-span-7"
        >
          <CategoricalChurnBarChart section={overview?.tenure_cohort_summary} height={310} />
        </ChartCard>

        <ChartCard
          title="High-Risk Customers Summary"
          subtitle={
            riskSummary
              ? `Scored via ${riskSummary.display_name} (${formatNumber(riskSummary.risk_distribution.high_count)} High-risk accounts)`
              : 'Train an ML model to enable live customer risk scoring'
          }
          actions={
            <Link to={riskSummary ? '/customers' : '/ml'} className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
              {riskSummary ? 'View All' : 'Train Model'}
            </Link>
          }
          loading={loading}
          empty={!riskSummary}
          emptyMessage="No active ML model trained yet. Visit Machine Learning to train and activate a model."
          className="lg:col-span-5"
        >
          {riskSummary && (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-2.5 text-center">
                <div className="rounded-xl bg-rose-50 dark:bg-rose-500/10 p-2.5 border border-rose-200/70 dark:border-rose-500/20">
                  <p className="text-[11px] font-semibold text-rose-700 dark:text-rose-300 uppercase">High Risk</p>
                  <p className="text-lg font-bold text-rose-800 dark:text-rose-200">{formatNumber(riskSummary.risk_distribution.high_count)}</p>
                  <p className="text-[11px] text-rose-600 dark:text-rose-400">{formatPercent(riskSummary.risk_distribution.high_pct, 1)}</p>
                </div>
                <div className="rounded-xl bg-amber-50 dark:bg-amber-500/10 p-2.5 border border-amber-200/70 dark:border-amber-500/20">
                  <p className="text-[11px] font-semibold text-amber-700 dark:text-amber-300 uppercase">Medium</p>
                  <p className="text-lg font-bold text-amber-800 dark:text-amber-200">{formatNumber(riskSummary.risk_distribution.medium_count)}</p>
                  <p className="text-[11px] text-amber-600 dark:text-amber-400">{formatPercent(riskSummary.risk_distribution.medium_pct, 1)}</p>
                </div>
                <div className="rounded-xl bg-emerald-50 dark:bg-emerald-500/10 p-2.5 border border-emerald-200/70 dark:border-emerald-500/20">
                  <p className="text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 uppercase">Low Risk</p>
                  <p className="text-lg font-bold text-emerald-800 dark:text-emerald-200">{formatNumber(riskSummary.risk_distribution.low_count)}</p>
                  <p className="text-[11px] text-emerald-600 dark:text-emerald-400">{formatPercent(riskSummary.risk_distribution.low_pct, 1)}</p>
                </div>
              </div>

              <DataTable
                keyField="customer_id"
                rows={riskSummary.top_high_risk_customers}
                columns={[
                  { key: 'customer_id', label: 'Customer ID', render: (r) => <span className="font-mono text-xs font-semibold">{r.customer_id}</span> },
                  { key: 'contract', label: 'Contract' },
                  { key: 'churn_probability_pct', label: 'Risk Prob.', align: 'right', render: (r) => <span className="font-semibold">{formatPercent(r.churn_probability_pct)}</span> },
                  { key: 'risk_level', label: 'Tier', render: (r) => <RiskBadge level={r.risk_level} /> },
                ]}
              />
            </div>
          )}
        </ChartCard>
      </div>

      {/* Business Insights Preview */}
      <ChartCard
        title="Key Automated Business Insights"
        subtitle="Statistical findings and prioritized retention actions computed from the active dataset"
        actions={
          <Link to="/insights" className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
            Full Insights Report <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        }
        loading={loading}
        empty={!insights || !insights.statistical_findings?.length}
      >
        {insights && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-2.5">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Top Statistical Findings
              </p>
              {insights.statistical_findings.slice(0, 3).map((f) => (
                <div key={f.finding_id} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-mono font-semibold text-indigo-600 dark:text-indigo-400">{f.finding_id}</span>
                    {f.is_statistically_significant && (
                      <span className="text-[11px] font-medium text-emerald-700 dark:text-emerald-300">p &lt; 0.05</span>
                    )}
                  </div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 mt-1">{f.headline}</p>
                  <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">{f.metric_summary}</p>
                </div>
              ))}
            </div>

            <div className="space-y-2.5">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Priority Retention Actions
              </p>
              {insights.business_recommendations.slice(0, 3).map((rec) => (
                <div key={rec.recommendation_id} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <PriorityBadge priority={rec.priority} />
                    <span className="text-xs text-slate-500 dark:text-slate-400">
                      {formatNumber(rec.impacted_customers)} impacted • {formatCurrency(rec.estimated_monthly_revenue_at_risk, 0)}/mo risk
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 mt-1.5">{rec.title}</p>
                  <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">{rec.action_plan}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </ChartCard>
    </div>
  )
}
