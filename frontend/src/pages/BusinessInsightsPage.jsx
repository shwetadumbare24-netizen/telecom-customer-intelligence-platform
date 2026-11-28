import { useEffect, useState } from 'react'
import { DollarSign, Lightbulb, ShieldAlert, TrendingUp } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import KpiCard from '../components/common/KpiCard'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner } from '../components/common/FeedbackStates'
import { PriorityBadge, SeverityBadge } from '../components/common/Badges'
import ReportExportButtons from '../components/common/ReportExportButtons'
import PlotlyChart from '../components/charts/PlotlyChart'
import { formatCurrency, formatNumber, formatPercent } from '../utils/formatters'

export default function BusinessInsightsPage() {
  const { activeDataset, activeModel } = usePlatform()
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
        const insRes = await apiClient.getBusinessInsights()
        if (!cancelled) setInsights(insRes)
        if (activeModel) {
          try {
            const riskRes = await apiClient.getCustomerRiskSummary({ top_n: 5 })
            if (!cancelled) setRiskSummary(riskRes)
          } catch {
            if (!cancelled) setRiskSummary(null)
          }
        }
      } catch (err) {
        if (!cancelled) setError(extractApiError(err, 'Failed to generate business insights.'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [activeDataset?.id, activeModel?.run_id])

  const segments = insights?.high_risk_segments || []

  return (
    <div className="space-y-6">
      <PageHeader
        title="Business Insights & Retention Strategy"
        subtitle="Separates statistically tested findings from prioritized retention recommendations and revenue exposure."
        actions={
          <ReportExportButtons
            onSuccess={(msg) => setExportSuccess(msg)}
            onError={(msg) => setError(msg)}
          />
        }
      />

      {exportSuccess && <AlertBanner variant="success" message={exportSuccess} />}
      {error && <AlertBanner variant="error" message={error} />}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Baseline Churn Rate"
          value={insights ? formatPercent(insights.baseline_churn_rate_pct) : '—'}
          icon={TrendingUp}
          accent="rose"
          loading={loading}
        />
        <KpiCard
          title="Observed Revenue at Risk"
          value={formatCurrency(insights?.total_monthly_revenue_at_risk, 0)}
          subtitle="Monthly charges of churned cohort"
          icon={DollarSign}
          accent="amber"
          loading={loading}
        />
        <KpiCard
          title="High-Risk Segments Found"
          value={formatNumber(segments.length)}
          subtitle="Composite cohorts with lift >= 1.35x"
          icon={ShieldAlert}
          accent="indigo"
          loading={loading}
        />
        <KpiCard
          title="ML Predicted High-Risk Rev."
          value={riskSummary ? formatCurrency(riskSummary.high_risk_monthly_revenue, 0) : 'No Active Model'}
          subtitle={riskSummary ? `${formatNumber(riskSummary.risk_distribution.high_count)} High-risk accounts` : 'Train model in ML tab'}
          icon={Lightbulb}
          accent="sky"
          loading={loading}
        />
      </div>

      {/* High Risk Segments */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <ChartCard
          title="High-Risk Customer Segments (Churn Rate %)"
          subtitle="Multi-attribute cohorts ranked by observed churn rate and lift over baseline"
          loading={loading}
          empty={!segments.length}
          className="lg:col-span-6"
        >
          <PlotlyChart
            height={340}
            data={[
              {
                type: 'bar',
                orientation: 'h',
                x: [...segments].reverse().map((s) => s.churn_rate_pct),
                y: [...segments].reverse().map((s) => s.segment_name),
                marker: { color: '#f43f5e' },
                hovertemplate: '<b>%{y}</b><br>Churn Rate: %{x:.2f}%<extra></extra>',
              },
            ]}
            layout={{
              margin: { t: 16, r: 24, b: 44, l: 250 },
              xaxis: { title: 'Churn Rate (%)', range: [0, 100] },
            }}
          />
        </ChartCard>

        <ChartCard
          title="Segment Exposure Table"
          subtitle="Sample size, lift multiplier, and monthly revenue at risk"
          loading={loading}
          empty={!segments.length}
          className="lg:col-span-6"
        >
          <DataTable
            keyField="segment_name"
            rows={segments}
            columns={[
              { key: 'segment_name', label: 'Segment Criteria', render: (s) => <span className="text-xs font-medium whitespace-normal">{s.segment_name}</span> },
              { key: 'customer_count', label: 'Customers', align: 'right', render: (s) => formatNumber(s.customer_count) },
              { key: 'churn_rate_pct', label: 'Churn %', align: 'right', render: (s) => <strong className="text-rose-600">{formatPercent(s.churn_rate_pct)}</strong> },
              { key: 'lift_vs_baseline', label: 'Lift', align: 'right', render: (s) => `${s.lift_vs_baseline}x` },
              { key: 'monthly_revenue_at_risk', label: 'Rev. at Risk', align: 'right', render: (s) => formatCurrency(s.monthly_revenue_at_risk, 0) },
            ]}
          />
        </ChartCard>
      </div>

      {/* Findings vs Recommendations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ChartCard
          title="Observed Statistical Findings"
          subtitle="Computed directly via Chi-square & Mann-Whitney U tests"
          loading={loading}
          empty={!insights?.statistical_findings?.length}
        >
          <div className="space-y-3">
            {(insights?.statistical_findings || []).map((f) => (
              <div key={f.finding_id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-1.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-indigo-600 dark:text-indigo-400">{f.finding_id}</span>
                    <SeverityBadge severity={f.severity} />
                  </div>
                  <span className="text-xs text-slate-500">
                    {f.statistical_test} • p = {f.p_value}
                  </span>
                </div>
                <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{f.headline}</p>
                <p className="text-xs text-slate-600 dark:text-slate-400">{f.metric_summary}</p>
              </div>
            ))}
          </div>
        </ChartCard>

        <ChartCard
          title="Prioritized Business Recommendations"
          subtitle="Actionable retention initiatives traced directly to statistical findings"
          loading={loading}
          empty={!insights?.business_recommendations?.length}
        >
          <div className="space-y-3">
            {(insights?.business_recommendations || []).map((rec) => (
              <div key={rec.recommendation_id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <PriorityBadge priority={rec.priority} />
                    <span className="font-mono text-xs text-slate-400">
                      Linked: {rec.linked_finding_ids.join(', ')}
                    </span>
                  </div>
                  <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">
                    {formatNumber(rec.impacted_customers)} customers • {formatCurrency(rec.estimated_monthly_revenue_at_risk, 0)}/mo
                  </span>
                </div>
                <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{rec.title}</p>
                <p className="text-xs text-slate-700 dark:text-slate-300">{rec.action_plan}</p>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 italic">Evidence: {rec.rationale}</p>
              </div>
            ))}
          </div>
        </ChartCard>
      </div>
    </div>
  )
}
