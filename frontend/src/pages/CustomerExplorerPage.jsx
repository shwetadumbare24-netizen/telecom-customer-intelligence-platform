import { useEffect, useState } from 'react'
import { Search, User, X } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner, LoadingSpinner, PaginationBar } from '../components/common/FeedbackStates'
import { ChurnBadge, RiskBadge } from '../components/common/Badges'
import { formatCurrency, formatPercent } from '../utils/formatters'

export default function CustomerExplorerPage() {
  const { activeDataset, activeModel } = usePlatform()
  const [filters, setFilters] = useState({
    search: '',
    contract: '',
    internet_service: '',
    payment_method: '',
    churn: '',
    risk_level: '',
  })
  const [queryState, setQueryState] = useState({ ...filters, page: 1 })
  const [listData, setListData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  // Detail modal/panel state
  const [selectedId, setSelectedId] = useState(null)
  const [detail, setDetail] = useState(null)
  const [loadingDetail, setLoadingDetail] = useState(false)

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
        const res = await apiClient.listCustomers({
          ...queryState,
          page_size: 15,
        })
        if (!cancelled) setListData(res)
      } catch (err) {
        if (!cancelled) setError(extractApiError(err, 'Failed to load customers.'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [activeDataset?.id, activeModel?.run_id, queryState])

  const openCustomerDetail = async (customerId) => {
    setSelectedId(customerId)
    setLoadingDetail(true)
    setDetail(null)
    try {
      const res = await apiClient.getCustomerDetail(customerId)
      setDetail(res)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoadingDetail(false)
    }
  }

  const submitSearch = (e) => {
    e.preventDefault()
    setQueryState({ ...filters, page: 1 })
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Customer Explorer"
        subtitle="Search individual accounts, filter by contract or predicted churn risk tier, and inspect customer-level risk drivers."
      />

      {error && <AlertBanner variant="error" message={error} />}

      {/* Search & Filters */}
      <form
        onSubmit={submitSearch}
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3"
      >
        <div className="relative lg:col-span-2">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search customerID (e.g. 7590-VHVEG)"
            value={filters.search}
            onChange={(e) => setFilters({ ...filters, search: e.target.value })}
            className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 pl-9 pr-3 py-2 text-xs"
          />
        </div>

        <select
          value={filters.contract}
          onChange={(e) => setFilters({ ...filters, contract: e.target.value })}
          className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
        >
          <option value="">All Contracts</option>
          <option value="Month-to-month">Month-to-month</option>
          <option value="One year">One year</option>
          <option value="Two year">Two year</option>
        </select>

        <select
          value={filters.internet_service}
          onChange={(e) => setFilters({ ...filters, internet_service: e.target.value })}
          className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
        >
          <option value="">All Internet</option>
          <option value="Fiber optic">Fiber optic</option>
          <option value="DSL">DSL</option>
          <option value="No">No Internet</option>
        </select>

        <select
          value={filters.churn}
          onChange={(e) => setFilters({ ...filters, churn: e.target.value })}
          className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
        >
          <option value="">All Actual Churn</option>
          <option value="Yes">Churned (Yes)</option>
          <option value="No">Retained (No)</option>
        </select>

        <select
          value={filters.risk_level}
          onChange={(e) => setFilters({ ...filters, risk_level: e.target.value })}
          disabled={!activeModel}
          className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs disabled:opacity-50"
        >
          <option value="">All Risk Tiers</option>
          <option value="High">High Risk</option>
          <option value="Medium">Medium Risk</option>
          <option value="Low">Low Risk</option>
        </select>

        <button
          type="submit"
          className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
        >
          Search & Filter
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <ChartCard
          title="Customer Directory"
          subtitle={
            listData
              ? `Dataset: ${listData.dataset_name} • ${
                  listData.model_available ? `Scored by Model #${listData.model_run_id}` : 'Train an ML model for risk tiers'
                }`
              : ''
          }
          loading={loading}
          empty={!listData || !listData.customers?.length}
          className={selectedId ? 'lg:col-span-7' : 'lg:col-span-12'}
        >
          {listData && (
            <div className="space-y-3">
              <DataTable
                keyField="customer_id"
                rows={listData.customers}
                onRowClick={(r) => openCustomerDetail(r.customer_id)}
                columns={[
                  { key: 'customer_id', label: 'Customer ID', render: (r) => <span className="font-mono text-xs font-semibold text-indigo-600 dark:text-indigo-400">{r.customer_id}</span> },
                  { key: 'contract', label: 'Contract' },
                  { key: 'tenure', label: 'Tenure', align: 'right', render: (r) => (r.tenure !== null ? `${r.tenure} mo` : '—') },
                  { key: 'monthly_charges', label: 'Monthly', align: 'right', render: (r) => formatCurrency(r.monthly_charges) },
                  { key: 'actual_churn', label: 'Actual', render: (r) => <ChurnBadge churn={r.actual_churn} /> },
                  {
                    key: 'churn_probability_pct',
                    label: 'Pred. Prob',
                    align: 'right',
                    render: (r) => (r.churn_probability_pct !== null ? <span className="font-semibold">{formatPercent(r.churn_probability_pct)}</span> : '—'),
                  },
                  { key: 'risk_level', label: 'Risk Tier', render: (r) => <RiskBadge level={r.risk_level} /> },
                ]}
              />
              <PaginationBar
                page={listData.page}
                totalPages={listData.total_pages}
                totalItems={listData.total_matching}
                pageSize={listData.page_size}
                onPageChange={(nextPage) => setQueryState((prev) => ({ ...prev, page: nextPage }))}
              />
            </div>
          )}
        </ChartCard>

        {selectedId && (
          <section className="lg:col-span-5 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-xs space-y-4 h-fit">
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-400">
                  <User className="h-4 w-4" />
                </div>
                <div>
                  <h2 className="text-base font-bold font-mono">{selectedId}</h2>
                  <p className="text-xs text-slate-500">Customer Intelligence Profile</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {loadingDetail ? (
              <div className="py-10">
                <LoadingSpinner label="Loading customer profile..." />
              </div>
            ) : detail ? (
              <div className="space-y-4">
                {detail.prediction ? (
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/50 p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold uppercase text-slate-500">Predicted Churn Risk</span>
                      <RiskBadge level={detail.prediction.risk_level} />
                    </div>
                    <p className="text-2xl font-bold">{formatPercent(detail.prediction.churn_probability_pct)}</p>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">{detail.prediction.disclaimer}</p>
                    <div className="pt-2 space-y-1.5">
                      <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">Top Risk Drivers</p>
                      {detail.prediction.top_factors.map((f) => (
                        <div key={f.feature} className="flex items-center justify-between text-xs">
                          <span className="text-slate-600 dark:text-slate-300">{f.feature}: <strong>{String(f.customer_value)}</strong></span>
                          <span className={f.effect === 'increases_risk' ? 'text-rose-600 font-semibold' : 'text-emerald-600 font-semibold'}>
                            {f.effect === 'increases_risk' ? '+Risk' : f.effect === 'decreases_risk' ? '-Risk' : 'Neutral'}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <AlertBanner variant="info" message={detail.prediction_notice || 'Train an ML model to display live predictions.'} />
                )}

                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-2.5">
                    <p className="text-slate-400">Tenure</p>
                    <p className="font-bold text-sm">{detail.cohort_comparison.customer_tenure ?? '—'} mo</p>
                    <p className="text-[11px] text-slate-400">Avg: {detail.cohort_comparison.dataset_avg_tenure}</p>
                  </div>
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-2.5">
                    <p className="text-slate-400">Monthly</p>
                    <p className="font-bold text-sm">{formatCurrency(detail.cohort_comparison.customer_monthly_charges)}</p>
                    <p className="text-[11px] text-slate-400">Avg: {formatCurrency(detail.cohort_comparison.dataset_avg_monthly_charges)}</p>
                  </div>
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-2.5">
                    <p className="text-slate-400">Actual</p>
                    <div className="mt-1 flex justify-center">
                      <ChurnBadge churn={detail.profile.Churn} />
                    </div>
                  </div>
                </div>

                <div className="max-h-64 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-800 divide-y divide-slate-100 dark:divide-slate-800 text-xs">
                  {Object.entries(detail.profile).map(([k, v]) => (
                    <div key={k} className="flex items-center justify-between px-3 py-2">
                      <span className="font-mono text-slate-500">{k}</span>
                      <span className="font-medium text-slate-800 dark:text-slate-200">{v === null ? 'null' : String(v)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </section>
        )}
      </div>
    </div>
  )
}
