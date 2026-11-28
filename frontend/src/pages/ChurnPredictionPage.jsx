import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertTriangle, Sparkles, Upload } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner } from '../components/common/FeedbackStates'
import { ChurnBadge, RiskBadge } from '../components/common/Badges'
import { ProbabilityGaugeChart } from '../components/charts/ChurnCharts'
import { formatPercent } from '../utils/formatters'

const DEFAULT_FORM = {
  gender: 'Female',
  SeniorCitizen: 0,
  Partner: 'No',
  Dependents: 'No',
  tenure: 3,
  PhoneService: 'Yes',
  MultipleLines: 'No',
  InternetService: 'Fiber optic',
  OnlineSecurity: 'No',
  OnlineBackup: 'No',
  DeviceProtection: 'No',
  TechSupport: 'No',
  StreamingTV: 'Yes',
  StreamingMovies: 'No',
  Contract: 'Month-to-month',
  PaperlessBilling: 'Yes',
  PaymentMethod: 'Electronic check',
  MonthlyCharges: 85.5,
  TotalCharges: 256.5,
}

const SELECT_FIELDS = {
  gender: ['Female', 'Male'],
  Partner: ['Yes', 'No'],
  Dependents: ['Yes', 'No'],
  PhoneService: ['Yes', 'No'],
  MultipleLines: ['No', 'Yes', 'No phone service'],
  InternetService: ['Fiber optic', 'DSL', 'No'],
  OnlineSecurity: ['No', 'Yes', 'No internet service'],
  OnlineBackup: ['No', 'Yes', 'No internet service'],
  DeviceProtection: ['No', 'Yes', 'No internet service'],
  TechSupport: ['No', 'Yes', 'No internet service'],
  StreamingTV: ['No', 'Yes', 'No internet service'],
  StreamingMovies: ['No', 'Yes', 'No internet service'],
  Contract: ['Month-to-month', 'One year', 'Two year'],
  PaperlessBilling: ['Yes', 'No'],
  PaymentMethod: [
    'Electronic check',
    'Mailed check',
    'Bank transfer (automatic)',
    'Credit card (automatic)',
  ],
}

export default function ChurnPredictionPage() {
  const navigate = useNavigate()
  const { activeModel } = usePlatform()
  const [mode, setMode] = useState('single')
  const [form, setForm] = useState(DEFAULT_FORM)
  const [singleResult, setSingleResult] = useState(null)
  const [bulkText, setBulkText] = useState('')
  const [bulkResult, setBulkResult] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  const handlePredictSingle = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const payload = {
        ...form,
        SeniorCitizen: Number(form.SeniorCitizen),
        tenure: Number(form.tenure),
        MonthlyCharges: Number(form.MonthlyCharges),
        TotalCharges: Number(form.TotalCharges),
      }
      const res = await apiClient.predictSingle(payload)
      setSingleResult(res)
    } catch (err) {
      setError(extractApiError(err, 'Prediction failed.'))
    } finally {
      setSubmitting(false)
    }
  }

  const handleBulkCsvFile = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    const text = await file.text()
    const lines = text.trim().split(/\r?\n/)
    if (lines.length < 2) {
      setError('CSV file must include a header row and at least one customer row.')
      return
    }
    const headers = lines[0].split(',').map((h) => h.trim())
    const records = lines.slice(1, 201).map((line) => {
      const values = line.split(',').map((v) => v.trim())
      const obj = {}
      headers.forEach((h, idx) => {
        obj[h] = values[idx] ?? ''
      })
      return obj
    })
    setBulkText(JSON.stringify(records, null, 2))
  }

  const handlePredictBulk = async (e) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const parsed = JSON.parse(bulkText)
      if (!Array.isArray(parsed) || parsed.length === 0) {
        throw new Error('Provide a non-empty JSON array of customer objects.')
      }
      const res = await apiClient.predictBulk(parsed)
      setBulkResult(res)
    } catch (err) {
      setError(extractApiError(err, err.message || 'Bulk prediction failed.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Churn Prediction Studio"
        subtitle="Score individual or batch customer profiles using the active trained ML pipeline with probabilistic risk tiers and explanations."
        actions={
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMode('single')}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
                mode === 'single'
                  ? 'bg-indigo-600 text-white'
                  : 'border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900'
              }`}
            >
              Single Customer
            </button>
            <button
              type="button"
              onClick={() => setMode('bulk')}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold ${
                mode === 'bulk'
                  ? 'bg-indigo-600 text-white'
                  : 'border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900'
              }`}
            >
              Bulk Prediction
            </button>
          </div>
        }
      />

      {!activeModel && (
        <AlertBanner
          variant="warning"
          title="No Active Model Found"
          message="Train and activate a churn prediction model before scoring customer profiles."
          actionLabel="Go to Machine Learning"
          onAction={() => navigate('/ml')}
        />
      )}

      {error && <AlertBanner variant="error" message={error} />}

      {mode === 'single' ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <ChartCard title="Customer Profile Input" subtitle="Configure customer attributes to score churn probability" className="lg:col-span-7">
            <form onSubmit={handlePredictSingle} className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 mb-1">SeniorCitizen</label>
                  <select
                    value={form.SeniorCitizen}
                    onChange={(e) => setForm({ ...form, SeniorCitizen: Number(e.target.value) })}
                    className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
                  >
                    <option value={0}>No (0)</option>
                    <option value={1}>Yes (1)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 mb-1">Tenure (Months)</label>
                  <input
                    type="number"
                    min={0}
                    value={form.tenure}
                    onChange={(e) => setForm({ ...form, tenure: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 mb-1">MonthlyCharges ($)</label>
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    value={form.MonthlyCharges}
                    onChange={(e) => setForm({ ...form, MonthlyCharges: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-500 mb-1">TotalCharges ($)</label>
                  <input
                    type="number"
                    min={0}
                    step="0.01"
                    value={form.TotalCharges}
                    onChange={(e) => setForm({ ...form, TotalCharges: e.target.value })}
                    className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {Object.entries(SELECT_FIELDS).map(([field, choices]) => (
                  <div key={field}>
                    <label className="block text-[11px] font-medium text-slate-500 mb-1">{field}</label>
                    <select
                      value={form[field]}
                      onChange={(e) => setForm({ ...form, [field]: e.target.value })}
                      className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs"
                    >
                      {choices.map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              <button
                type="submit"
                disabled={submitting || !activeModel}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                {submitting ? 'Scoring Customer...' : 'Predict Churn Risk'}
              </button>
            </form>
          </ChartCard>

          <ChartCard
            title="Prediction Result & Risk Explanation"
            subtitle={singleResult ? `Model: ${singleResult.display_name} (Run #${singleResult.model_run_id})` : 'Submit the form to score churn probability'}
            empty={!singleResult}
            emptyMessage="Configure customer attributes and click Predict Churn Risk."
            className="lg:col-span-5"
          >
            {singleResult && (
              <div className="space-y-4">
                <ProbabilityGaugeChart probabilityPct={singleResult.churn_probability_pct} height={240} />

                <div className="grid grid-cols-2 gap-3 text-center">
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-3">
                    <p className="text-[11px] uppercase text-slate-400 font-semibold">Risk Tier</p>
                    <div className="mt-1.5 flex justify-center">
                      <RiskBadge level={singleResult.risk_level} />
                    </div>
                  </div>
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-3">
                    <p className="text-[11px] uppercase text-slate-400 font-semibold">Predicted Class</p>
                    <div className="mt-1.5 flex justify-center">
                      <ChurnBadge churn={singleResult.predicted_churn} />
                    </div>
                  </div>
                </div>

                <div className="rounded-xl border border-amber-200 dark:border-amber-500/30 bg-amber-50/70 dark:bg-amber-500/10 p-3 text-xs text-amber-900 dark:text-amber-200 flex items-start gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-semibold">Probabilistic Estimate Notice</p>
                    <p>{singleResult.disclaimer}</p>
                    <p className="mt-1 opacity-80">{singleResult.risk_thresholds_note}</p>
                  </div>
                </div>

                <div className="space-y-2">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Top Influencing Factors</p>
                  {singleResult.top_factors.map((factor) => (
                    <div
                      key={factor.feature}
                      className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs"
                    >
                      <span className="text-slate-700 dark:text-slate-200">{factor.explanation}</span>
                      <span
                        className={`font-semibold shrink-0 ml-2 ${
                          factor.effect === 'increases_risk'
                            ? 'text-rose-600'
                            : factor.effect === 'decreases_risk'
                            ? 'text-emerald-600'
                            : 'text-slate-400'
                        }`}
                      >
                        {factor.effect === 'increases_risk' ? '▲ Risk' : factor.effect === 'decreases_risk' ? '▼ Risk' : '—'}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </ChartCard>
        </div>
      ) : (
        <div className="space-y-5">
          <ChartCard title="Bulk Customer Scoring" subtitle="Upload a CSV (up to 200 rows) or paste a JSON array of customer records">
            <form onSubmit={handlePredictBulk} className="space-y-3">
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <label className="inline-flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700 px-3.5 py-2 text-xs font-semibold cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800">
                  <Upload className="h-4 w-4" /> Load CSV File
                  <input type="file" accept=".csv" className="hidden" onChange={handleBulkCsvFile} />
                </label>
                <button
                  type="button"
                  onClick={() => setBulkText(JSON.stringify([DEFAULT_FORM], null, 2))}
                  className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                >
                  Insert Current Form as JSON Sample
                </button>
              </div>
              <textarea
                rows={7}
                value={bulkText}
                onChange={(e) => setBulkText(e.target.value)}
                placeholder='[{"Contract": "Month-to-month", "tenure": 2, "MonthlyCharges": 85.5, ...}]'
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-3 font-mono text-xs"
              />
              <button
                type="submit"
                disabled={submitting || !activeModel || !bulkText.trim()}
                className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {submitting ? 'Scoring Batch...' : 'Run Bulk Prediction'}
              </button>
            </form>
          </ChartCard>

          {bulkResult && (
            <ChartCard
              title="Bulk Prediction Results"
              subtitle={`Scored ${bulkResult.total_scored} customer(s) • Avg Probability: ${formatPercent(bulkResult.avg_churn_probability_pct)}`}
            >
              <div className="space-y-4">
                <AlertBanner variant="info" message={bulkResult.disclaimer} />
                <DataTable
                  rows={bulkResult.predictions}
                  columns={[
                    { key: 'idx', label: '#', render: (r) => r.customer_id || 'Row' },
                    { key: 'churn_probability_pct', label: 'Probability', align: 'right', render: (r) => <strong>{formatPercent(r.churn_probability_pct)}</strong> },
                    { key: 'predicted_churn', label: 'Predicted', render: (r) => <ChurnBadge churn={r.predicted_churn} /> },
                    { key: 'risk_level', label: 'Risk Tier', render: (r) => <RiskBadge level={r.risk_level} /> },
                    { key: 'driver', label: 'Top Driver', render: (r) => <span className="text-xs">{r.top_factors?.[0]?.explanation || '—'}</span> },
                  ]}
                />
              </div>
            </ChartCard>
          )}
        </div>
      )}
    </div>
  )
}
