import { useEffect, useState } from 'react'
import { Download, Play, ShieldCheck, Sparkles } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import KpiCard from '../components/common/KpiCard'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner } from '../components/common/FeedbackStates'
import { SeverityBadge, StageBadge } from '../components/common/Badges'
import { formatDateTime, formatNumber } from '../utils/formatters'

const inFlightLatestValidation = new Map()

function fetchLatestValidationOnce(datasetId) {
  if (!inFlightLatestValidation.has(datasetId)) {
    const promise = apiClient.getLatestValidation(datasetId, true).finally(() => {
      inFlightLatestValidation.delete(datasetId)
    })
    inFlightLatestValidation.set(datasetId, promise)
  }
  return inFlightLatestValidation.get(datasetId)
}

export default function QualityCleaningPage() {
  const { activeDataset, refreshPlatform } = usePlatform()
  const [validation, setValidation] = useState(null)
  const [valHistory, setValHistory] = useState([])
  const [cleanResult, setCleanResult] = useState(null)
  const [cleanHistory, setCleanHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [runningVal, setRunningVal] = useState(false)
  const [runningClean, setRunningClean] = useState(false)
  const [feedback, setFeedback] = useState(null)

  const [options, setOptions] = useState({
    trim_whitespace: true,
    coerce_numeric_columns: true,
    total_charges_missing_strategy: 'zero_if_tenure_zero_else_median',
    remove_duplicate_rows: true,
    remove_duplicate_customer_ids: true,
    normalize_categories: true,
    cap_iqr_outliers: false,
    output_format: 'csv',
    activate_cleaned_dataset: true,
  })

  const loadHistoryAndLatest = async () => {
    if (!activeDataset) {
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      const latestVal = await fetchLatestValidationOnce(activeDataset.id)
      setValidation(latestVal)

      const [vhRes, chRes] = await Promise.all([
        apiClient.getValidationHistory(null, 15),
        apiClient.getCleaningHistory(null, 15),
      ])
      setValHistory(vhRes.runs || [])
      setCleanHistory(chRes.runs || [])
    } catch (err) {
      setValidation(null)
      setFeedback({ variant: 'error', message: extractApiError(err) })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadHistoryAndLatest()
  }, [activeDataset?.id])

  const handleRunValidation = async () => {
    if (!activeDataset) return
    setRunningVal(true)
    setFeedback(null)
    try {
      const res = await apiClient.runValidation(activeDataset.id)
      setValidation(res)
      await refreshPlatform()
      const vhRes = await apiClient.getValidationHistory(null, 15)
      setValHistory(vhRes.runs || [])
      setFeedback({
        variant: 'success',
        message: `Validation complete: Quality Score ${res.summary.data_quality_score}/100 (${res.summary.total_issues} issue(s) logged).`,
      })
    } catch (err) {
      setFeedback({ variant: 'error', message: extractApiError(err) })
    } finally {
      setRunningVal(false)
    }
  }

  const handleRunCleaning = async () => {
    if (!activeDataset) return
    setRunningClean(true)
    setFeedback(null)
    try {
      const res = await apiClient.runCleaning(activeDataset.id, options)
      setCleanResult(res)
      await refreshPlatform()
      const [latestVal, chRes, vhRes] = await Promise.all([
        fetchLatestValidationOnce(res.cleaned_dataset.id),
        apiClient.getCleaningHistory(null, 15),
        apiClient.getValidationHistory(null, 15),
      ])
      setValidation(latestVal)
      setCleanHistory(chRes.runs || [])
      setValHistory(vhRes.runs || [])
      setFeedback({
        variant: 'success',
        message: `Cleaned dataset '${res.cleaned_dataset.filename}' saved non-destructively (Score: ${res.comparison.before.data_quality_score} → ${res.comparison.after.data_quality_score}).`,
      })
    } catch (err) {
      setFeedback({ variant: 'error', message: extractApiError(err) })
    } finally {
      setRunningClean(false)
    }
  }

  const summary = validation?.summary
  const comp = cleanResult?.comparison
  const displayedScore =
    summary?.data_quality_score ?? activeDataset?.data_quality_score ?? null

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Quality & Non-Destructive Cleaning"
        subtitle="Audit missing/blank values, duplicates, schema mismatches, and outliers, then generate a clean dataset without altering raw files."
        badge={activeDataset ? <StageBadge stage={activeDataset.stage} /> : null}
        actions={
          <div className="flex items-center gap-2.5 flex-wrap">
            <button
              type="button"
              onClick={handleRunValidation}
              disabled={runningVal || !activeDataset}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5 text-indigo-600" />
              {runningVal ? 'Validating...' : 'Run Validation Engine'}
            </button>
            {activeDataset && (
              <>
                <button
                  type="button"
                  onClick={() => apiClient.downloadDatasetFile(activeDataset.id, 'csv')}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" /> CSV
                </button>
                <button
                  type="button"
                  onClick={() => apiClient.downloadDatasetFile(activeDataset.id, 'xlsx')}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800"
                >
                  <Download className="h-3.5 w-3.5" /> Excel
                </button>
              </>
            )}
          </div>
        }
      />

      {feedback && <AlertBanner variant={feedback.variant} message={feedback.message} />}

      {/* Validation KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Data Quality Score"
          value={displayedScore !== null ? `${displayedScore.toFixed(2)} / 100` : 'Not Run'}
          subtitle={
            validation
              ? `Dataset: ${validation.dataset_name}`
              : activeDataset
              ? `Active: ${activeDataset.name} (Click Run Validation for full profile)`
              : 'Click Run Validation Engine'
          }
          icon={ShieldCheck}
          accent="emerald"
          loading={loading}
        />
        <KpiCard
          title="Missing & Blank Cells"
          value={summary ? formatNumber(summary.total_missing_or_blank_cells) : '—'}
          subtitle={summary ? `Nulls: ${summary.total_null_cells} • Blanks: ${summary.total_blank_whitespace_cells}` : ''}
          accent="amber"
          loading={loading}
        />
        <KpiCard
          title="Duplicates Detected"
          value={summary ? formatNumber(summary.duplicate_row_count + summary.duplicate_customer_id_count) : '—'}
          subtitle={summary ? `Rows: ${summary.duplicate_row_count} • IDs: ${summary.duplicate_customer_id_count}` : ''}
          accent="rose"
          loading={loading}
        />
        <KpiCard
          title="Validation Issues"
          value={summary ? formatNumber(summary.total_issues) : '—'}
          subtitle={
            summary
              ? `Critical: ${summary.severity_counts.critical} • High: ${summary.severity_counts.high} • Med: ${summary.severity_counts.medium}`
              : ''
          }
          accent="indigo"
          loading={loading}
        />
      </div>

      {/* Cleaning Workbench & Before/After Comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <ChartCard
          title="Non-Destructive Cleaning Configuration"
          subtitle="Creates a new cleaned output in backend/data/cleaned/ while keeping raw CSV immutable"
          className="lg:col-span-5"
        >
          <div className="space-y-3 text-sm">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                TotalCharges Missing Strategy
              </label>
              <select
                value={options.total_charges_missing_strategy}
                onChange={(e) => setOptions({ ...options, total_charges_missing_strategy: e.target.value })}
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs font-medium"
              >
                <option value="zero_if_tenure_zero_else_median">0.0 if tenure == 0, else Median (Recommended)</option>
                <option value="median">Impute Median</option>
                <option value="mean">Impute Mean</option>
                <option value="drop_rows">Drop Missing Rows</option>
              </select>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs pt-1">
              {[
                ['trim_whitespace', 'Trim whitespace & blanks'],
                ['coerce_numeric_columns', 'Coerce numeric columns'],
                ['remove_duplicate_rows', 'Remove duplicate rows'],
                ['remove_duplicate_customer_ids', 'Deduplicate customerID'],
                ['normalize_categories', 'Normalize category casing'],
                ['cap_iqr_outliers', 'Cap 1.5×IQR outliers'],
              ].map(([key, label]) => (
                <label key={key} className="flex items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-2.5 py-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={options[key]}
                    onChange={(e) => setOptions({ ...options, [key]: e.target.checked })}
                    className="rounded border-slate-300 text-indigo-600"
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-3 pt-1">
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">Output Format</label>
                <select
                  value={options.output_format}
                  onChange={(e) => setOptions({ ...options, output_format: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-xs font-medium"
                >
                  <option value="csv">CSV (.csv)</option>
                  <option value="xlsx">Excel (.xlsx)</option>
                </select>
              </div>
              <div className="flex items-end">
                <button
                  type="button"
                  onClick={handleRunCleaning}
                  disabled={runningClean || !activeDataset}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {runningClean ? 'Cleaning...' : 'Run Cleaning'}
                </button>
              </div>
            </div>
          </div>
        </ChartCard>

        <ChartCard
          title="Before & After Comparison"
          subtitle={comp ? `Cleaned Dataset ID ${cleanResult.cleaned_dataset.id} created` : 'Run cleaning to inspect before-and-after quality improvements'}
          empty={!comp}
          emptyMessage="Run Non-Destructive Cleaning to see row preservation, missing-cell resolution, and quality score improvement."
          className="lg:col-span-7"
        >
          {comp && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="rounded-xl bg-emerald-50 dark:bg-emerald-500/10 p-3 border border-emerald-200 dark:border-emerald-500/20">
                  <p className="text-[11px] font-semibold uppercase text-emerald-700 dark:text-emerald-300">Quality Delta</p>
                  <p className="text-lg font-bold text-emerald-800 dark:text-emerald-200">
                    +{comp.quality_score_delta.toFixed(2)}
                  </p>
                  <p className="text-[11px] text-emerald-600 dark:text-emerald-400">
                    {comp.before.data_quality_score} → {comp.after.data_quality_score}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 border border-slate-200 dark:border-slate-700">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">Rows Preserved</p>
                  <p className="text-lg font-bold">{comp.rows_preserved_pct}%</p>
                  <p className="text-[11px] text-slate-400">{comp.rows_removed} removed</p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 border border-slate-200 dark:border-slate-700">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">Cells Resolved</p>
                  <p className="text-lg font-bold">{comp.missing_cells_resolved}</p>
                  <p className="text-[11px] text-slate-400">Type fixes: {comp.type_fixes_count}</p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 border border-slate-200 dark:border-slate-700">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">Duplicates Dropped</p>
                  <p className="text-lg font-bold">{comp.duplicates_removed}</p>
                  <p className="text-[11px] text-slate-400">After: {comp.after.total_issues} issue(s)</p>
                </div>
              </div>

              <DataTable
                rows={cleanResult.actions_taken}
                columns={[
                  { key: 'step', label: 'Action Step', render: (a) => <span className="font-mono text-xs font-semibold">{a.step}</span> },
                  { key: 'column', label: 'Column', render: (a) => a.column || 'All' },
                  { key: 'affected_rows', label: 'Affected', align: 'right', render: (a) => formatNumber(a.affected_rows) },
                  { key: 'description', label: 'Decision & Outcome', render: (a) => <span className="text-xs whitespace-normal">{a.description}</span> },
                ]}
              />
            </div>
          )}
        </ChartCard>
      </div>

      {/* Issues & Column Quality Profiling */}
      <ChartCard
        title="Detected Validation Issues"
        subtitle="Severity-ranked anomalies with automated remediation recommendations"
        loading={loading}
        empty={!validation || !validation.issues?.length}
        emptyMessage={
          validation
            ? 'No validation issues detected — dataset passed all quality checks.'
            : 'No validation run recorded for the active dataset yet.'
        }
      >
        {validation && (
          <DataTable
            keyField="issue_id"
            rows={validation.issues}
            columns={[
              { key: 'issue_id', label: 'ID', render: (i) => <span className="font-mono text-xs">{i.issue_id}</span> },
              { key: 'severity', label: 'Severity', render: (i) => <SeverityBadge severity={i.severity} /> },
              { key: 'column', label: 'Column', render: (i) => <span className="font-mono text-xs font-semibold">{i.column || 'Dataset'}</span> },
              { key: 'affected_count', label: 'Affected', align: 'right', render: (i) => `${formatNumber(i.affected_count)} (${i.affected_pct}%)` },
              { key: 'title', label: 'Issue', render: (i) => <span className="font-medium whitespace-normal">{i.title}</span> },
              { key: 'recommendation', label: 'Recommendation', render: (i) => <span className="text-xs text-slate-500 dark:text-slate-400 whitespace-normal">{i.recommendation}</span> },
            ]}
          />
        )}
      </ChartCard>

      <ChartCard
        title="Column-Level Quality Profiling"
        subtitle="Null/blank rates, IQR outlier counts, and summary statistics per column"
        loading={loading}
        empty={!validation?.column_profiles?.length}
      >
        {validation && (
          <DataTable
            keyField="name"
            rows={validation.column_profiles}
            maxHeightClass="max-h-96 overflow-y-auto"
            columns={[
              { key: 'name', label: 'Column', render: (c) => <span className="font-mono text-xs font-semibold">{c.name}</span> },
              { key: 'pandas_dtype', label: 'Dtype', render: (c) => <span className="font-mono text-xs">{c.pandas_dtype}</span> },
              { key: 'null_count', label: 'Nulls', align: 'right' },
              { key: 'blank_whitespace_count', label: 'Blanks', align: 'right' },
              { key: 'unique_count', label: 'Unique', align: 'right', render: (c) => formatNumber(c.unique_count) },
              { key: 'outlier_count', label: 'IQR Outliers', align: 'right', render: (c) => formatNumber(c.outlier_count) },
              { key: 'median', label: 'Median', align: 'right', render: (c) => (c.median !== null ? c.median : '—') },
              { key: 'mean', label: 'Mean', align: 'right', render: (c) => (c.mean !== null ? c.mean : '—') },
            ]}
          />
        )}
      </ChartCard>

      {/* Run Histories */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ChartCard title="Validation Run History" empty={!valHistory.length}>
          <DataTable
            keyField="run_id"
            rows={valHistory}
            columns={[
              { key: 'run_id', label: 'Run #', render: (r) => `#${r.run_id}` },
              { key: 'dataset_name', label: 'Dataset' },
              { key: 'data_quality_score', label: 'Score', align: 'right', render: (r) => `${r.data_quality_score}/100` },
              { key: 'total_issues', label: 'Issues', align: 'right' },
              { key: 'created_at', label: 'Timestamp', render: (r) => <span className="text-xs">{formatDateTime(r.created_at)}</span> },
            ]}
          />
        </ChartCard>

        <ChartCard title="Cleaning Run History" empty={!cleanHistory.length}>
          <DataTable
            keyField="run_id"
            rows={cleanHistory}
            columns={[
              { key: 'run_id', label: 'Run #', render: (r) => `#${r.run_id}` },
              { key: 'cleaned_dataset_name', label: 'Output Dataset' },
              {
                key: 'delta',
                label: 'Score Change',
                align: 'right',
                render: (r) => `${r.before_summary?.data_quality_score} → ${r.after_summary?.data_quality_score}`,
              },
              { key: 'created_at', label: 'Timestamp', render: (r) => <span className="text-xs">{formatDateTime(r.created_at)}</span> },
            ]}
          />
        </ChartCard>
      </div>
    </div>
  )
}
