import { useEffect, useState } from 'react'
import { Filter, RotateCcw } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import ChartCard from '../components/common/ChartCard'
import { AlertBanner } from '../components/common/FeedbackStates'
import { StageBadge } from '../components/common/Badges'
import {
  BoxPlotChurnChart,
  CategoricalChurnBarChart,
  ChurnDonutChart,
  HeatmapPlotlyChart,
  HistogramChurnChart,
} from '../components/charts/ChurnCharts'
import { formatNumber } from '../utils/formatters'

const INITIAL_FILTERS = {
  contract: '',
  internet_service: '',
  payment_method: '',
  senior_citizen: '',
  churn: '',
  min_tenure: '',
  max_tenure: '',
}

export default function EdaPage() {
  const { activeDataset } = usePlatform()
  const [filters, setFilters] = useState(INITIAL_FILTERS)
  const [appliedFilters, setAppliedFilters] = useState(INITIAL_FILTERS)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [activeTab, setActiveTab] = useState('categorical')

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
        const res = await apiClient.getConsolidatedAnalytics(appliedFilters)
        if (!cancelled) setData(res)
      } catch (err) {
        if (!cancelled) setError(extractApiError(err, 'Failed to compute EDA analytics.'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [activeDataset?.id, appliedFilters])

  const catEda = data?.categorical_eda
  const distEda = data?.distribution_eda
  const svcEda = data?.service_eda
  const corrEda = data?.correlation_eda
  const avail = catEda?.available_filters
  const ctx = catEda?.context

  const applyFilterForm = (e) => {
    e.preventDefault()
    setAppliedFilters({ ...filters })
  }

  const resetFilters = () => {
    setFilters(INITIAL_FILTERS)
    setAppliedFilters(INITIAL_FILTERS)
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Exploratory Data Analysis"
        subtitle="Interactive categorical breakdowns, charge distributions, box plots, service bundles, and correlation heatmaps."
        badge={
          ctx ? (
            <div className="flex items-center gap-2">
              <StageBadge stage={ctx.stage} />
              <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                {formatNumber(ctx.total_rows_filtered)} / {formatNumber(ctx.total_rows_unfiltered)} customers
              </span>
            </div>
          ) : null
        }
      />

      {error && <AlertBanner variant="error" title="EDA Error" message={error} />}

      {/* Interactive Filters Bar */}
      <form
        onSubmit={applyFilterForm}
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-xs"
      >
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-3">
          <Filter className="h-3.5 w-3.5" /> Interactive Cohort Filters
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <select
            value={filters.contract}
            onChange={(e) => setFilters({ ...filters, contract: e.target.value })}
            className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs font-medium"
          >
            <option value="">All Contracts</option>
            {(avail?.contracts || []).map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          <select
            value={filters.internet_service}
            onChange={(e) => setFilters({ ...filters, internet_service: e.target.value })}
            className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs font-medium"
          >
            <option value="">All Internet Services</option>
            {(avail?.internet_services || []).map((v) => (
              <option key={v} value={v}>{v}</option>
            ))}
          </select>

          <select
            value={filters.payment_method}
            onChange={(e) => setFilters({ ...filters, payment_method: e.target.value })}
            className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs font-medium"
          >
            <option value="">All Payment Methods</option>
            {(avail?.payment_methods || []).map((v) => (
              <option key={v} value={v}>{v}</option>
            ))}
          </select>

          <select
            value={filters.senior_citizen}
            onChange={(e) => setFilters({ ...filters, senior_citizen: e.target.value })}
            className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs font-medium"
          >
            <option value="">All Age Groups</option>
            <option value="0">Non-Senior (0)</option>
            <option value="1">Senior Citizen (1)</option>
          </select>

          <div className="flex items-center gap-2">
            <input
              type="number"
              min={0}
              placeholder="Min tenure"
              value={filters.min_tenure}
              onChange={(e) => setFilters({ ...filters, min_tenure: e.target.value })}
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
            />
            <input
              type="number"
              min={0}
              placeholder="Max tenure"
              value={filters.max_tenure}
              onChange={(e) => setFilters({ ...filters, max_tenure: e.target.value })}
              className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
            />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="submit"
              className="flex-1 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              Apply
            </button>
            <button
              type="button"
              onClick={resetFilters}
              title="Reset filters"
              className="rounded-xl border border-slate-200 dark:border-slate-700 p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <RotateCcw className="h-4 w-4" />
            </button>
          </div>
        </div>
      </form>

      {/* Section Tabs */}
      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        {[
          ['categorical', 'Categorical Breakdowns'],
          ['distributions', 'Distributions & Box Plots'],
          ['services', 'Services & Add-ons'],
          ['correlations', 'Correlations & Heatmaps'],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setActiveTab(id)}
            className={`rounded-xl px-4 py-2 text-xs font-semibold whitespace-nowrap transition-colors ${
              activeTab === id
                ? 'bg-indigo-600 text-white shadow-xs'
                : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {activeTab === 'categorical' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <ChartCard title="Churn Distribution" loading={loading} empty={!catEda?.churn_distribution}>
            <ChurnDonutChart pieData={catEda?.churn_distribution} />
          </ChartCard>
          <ChartCard title="Contract Type Analysis" loading={loading} empty={!catEda?.by_contract}>
            <CategoricalChurnBarChart section={catEda?.by_contract} />
          </ChartCard>
          <ChartCard title="Internet Service Analysis" loading={loading} empty={!catEda?.by_internet_service}>
            <CategoricalChurnBarChart section={catEda?.by_internet_service} />
          </ChartCard>
          <ChartCard title="Payment Method Analysis" loading={loading} empty={!catEda?.by_payment_method}>
            <CategoricalChurnBarChart section={catEda?.by_payment_method} />
          </ChartCard>
          <ChartCard title="Senior Citizen Status" loading={loading} empty={!catEda?.by_senior_citizen}>
            <CategoricalChurnBarChart section={catEda?.by_senior_citizen} />
          </ChartCard>
          <ChartCard title="Paperless Billing" loading={loading} empty={!catEda?.by_paperless_billing}>
            <CategoricalChurnBarChart section={catEda?.by_paperless_billing} />
          </ChartCard>
        </div>
      )}

      {activeTab === 'distributions' && (
        <div className="space-y-5">
          <ChartCard title="Tenure Cohorts" loading={loading} empty={!distEda?.by_tenure_group}>
            <CategoricalChurnBarChart section={distEda?.by_tenure_group} />
          </ChartCard>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <ChartCard title="Monthly Charges Histogram" loading={loading} empty={!distEda?.monthly_charges_distribution}>
              <HistogramChurnChart histogram={distEda?.monthly_charges_distribution?.histogram} />
            </ChartCard>
            <ChartCard title="Monthly Charges Box Plot (by Churn)" loading={loading} empty={!distEda?.monthly_charges_distribution}>
              <BoxPlotChurnChart boxPlots={distEda?.monthly_charges_distribution?.box_plots} yTitle="Monthly Charges ($)" />
            </ChartCard>

            <ChartCard title="Total Charges Histogram" loading={loading} empty={!distEda?.total_charges_distribution}>
              <HistogramChurnChart histogram={distEda?.total_charges_distribution?.histogram} />
            </ChartCard>
            <ChartCard title="Total Charges Box Plot (by Churn)" loading={loading} empty={!distEda?.total_charges_distribution}>
              <BoxPlotChurnChart boxPlots={distEda?.total_charges_distribution?.box_plots} yTitle="Total Charges ($)" />
            </ChartCard>

            <ChartCard title="Tenure Histogram (Months)" loading={loading} empty={!distEda?.tenure_distribution}>
              <HistogramChurnChart histogram={distEda?.tenure_distribution?.histogram} />
            </ChartCard>
            <ChartCard title="Tenure Box Plot (by Churn)" loading={loading} empty={!distEda?.tenure_distribution}>
              <BoxPlotChurnChart boxPlots={distEda?.tenure_distribution?.box_plots} yTitle="Tenure (Months)" />
            </ChartCard>
          </div>
        </div>
      )}

      {activeTab === 'services' && (
        <div className="space-y-5">
          <ChartCard
            title="Internet Add-on Bundle Depth vs. Churn"
            subtitle="Customers subscribing to more security/support/streaming add-ons exhibit markedly lower churn"
            loading={loading}
            empty={!svcEda?.addon_bundle_depth}
          >
            <CategoricalChurnBarChart section={svcEda?.addon_bundle_depth} />
          </ChartCard>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {(svcEda?.service_breakdowns || []).map((section) => (
              <ChartCard key={section.feature} title={section.title} loading={loading}>
                <CategoricalChurnBarChart section={section} height={280} />
              </ChartCard>
            ))}
          </div>
        </div>
      )}

      {activeTab === 'correlations' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <ChartCard title="Pearson Correlation Heatmap" loading={loading} empty={!corrEda?.pearson_heatmap}>
              <HeatmapPlotlyChart heatmap={corrEda?.pearson_heatmap} zmin={-1} zmax={1} />
            </ChartCard>
            <ChartCard title="Spearman Rank Correlation Heatmap" loading={loading} empty={!corrEda?.spearman_heatmap}>
              <HeatmapPlotlyChart heatmap={corrEda?.spearman_heatmap} zmin={-1} zmax={1} />
            </ChartCard>
          </div>

          <ChartCard
            title="2D Customer Segmentation Risk Heatmap (Contract × Tenure Cohort)"
            subtitle="Cell values show observed churn rate (%) and cohort size"
            loading={loading}
            empty={!corrEda?.contract_tenure_heatmap}
          >
            <HeatmapPlotlyChart
              heatmap={corrEda?.contract_tenure_heatmap}
              colorscale="YlOrRd"
              reversescale={false}
              zmin={0}
              zmax={75}
              height={340}
            />
          </ChartCard>
        </div>
      )}
    </div>
  )
}
