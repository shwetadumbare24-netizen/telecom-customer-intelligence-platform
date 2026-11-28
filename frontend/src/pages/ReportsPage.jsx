import { useEffect, useState } from 'react'
import { Download, FileSpreadsheet, FileText, Loader2 } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner } from '../components/common/FeedbackStates'
import { formatBytes, formatDateTime } from '../utils/formatters'

export default function ReportsPage() {
  const { activeDataset, activeModel } = usePlatform()
  const [reports, setReports] = useState([])
  const [title, setTitle] = useState('')
  const [includeCustomerSheet, setIncludeCustomerSheet] = useState(true)
  const [loadingHistory, setLoadingHistory] = useState(true)
  const [generatingType, setGeneratingType] = useState(null)
  const [feedback, setFeedback] = useState(null)

  const loadReports = async () => {
    setLoadingHistory(true)
    try {
      const res = await apiClient.listReports(null, 30)
      setReports(res.reports || [])
    } catch (err) {
      setFeedback({ variant: 'error', message: extractApiError(err, 'Failed to load report history.') })
    } finally {
      setLoadingHistory(false)
    }
  }

  useEffect(() => {
    loadReports()
  }, [])

  const handleGenerate = async (reportType) => {
    if (!activeDataset) return
    setGeneratingType(reportType)
    setFeedback(null)
    try {
      const meta = await apiClient.generateReport({
        report_type: reportType,
        dataset_id: activeDataset.id,
        model_run_id: activeModel?.run_id || null,
        title: title.trim() || null,
        include_customer_data_sheet: includeCustomerSheet,
      })
      await apiClient.downloadReportFile(meta.id, meta.filename)
      await loadReports()
      setFeedback({
        variant: 'success',
        message: `${reportType.toUpperCase()} report '${meta.filename}' generated and downloaded (${formatBytes(meta.file_size_bytes)}).`,
      })
    } catch (err) {
      setFeedback({ variant: 'error', message: extractApiError(err, `Failed to generate ${reportType.toUpperCase()} report.`) })
    } finally {
      setGeneratingType(null)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Executive Reports & Exports"
        subtitle="Generate board-ready PDF executive reports and multi-sheet Excel workbooks directly from live dataset analytics, quality audits, and ML evaluations."
      />

      {feedback && <AlertBanner variant={feedback.variant} message={feedback.message} />}

      {/* Report Configuration */}
      <ChartCard
        title="Report Export Configuration"
        subtitle={
          activeDataset
            ? `Active source: ${activeDataset.name} (${activeDataset.stage.toUpperCase()}) • Model: ${
                activeModel ? `${activeModel.display_name} (#${activeModel.run_id})` : 'None trained yet'
              }`
            : 'No active dataset selected'
        }
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                Custom Report Title (optional)
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Q4 Telecom Churn Intelligence Executive Summary"
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-3 py-2 text-sm"
              />
            </div>

            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700 dark:text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeCustomerSheet}
                  onChange={(e) => setIncludeCustomerSheet(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600"
                />
                Include full scored Customer Analytics sheet in Excel workbook
              </label>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-1">
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-5 flex flex-col justify-between gap-4">
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 text-rose-600 dark:text-rose-400 font-semibold text-sm">
                  <FileText className="h-5 w-5" />
                  Executive PDF Report
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Includes KPI summary table, embedded Matplotlib charts (churn distribution, contract churn, tenure trend, ML comparison), data quality findings, ML metrics, and strategic recommendations.
                </p>
              </div>
              <button
                type="button"
                disabled={!activeDataset || generatingType !== null}
                onClick={() => handleGenerate('pdf')}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-rose-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
              >
                {generatingType === 'pdf' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                {generatingType === 'pdf' ? 'Generating PDF...' : 'Generate & Download PDF'}
              </button>
            </div>

            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-5 flex flex-col justify-between gap-4">
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 text-emerald-600 dark:text-emerald-400 font-semibold text-sm">
                  <FileSpreadsheet className="h-5 w-5" />
                  Multi-Sheet Excel Workbook (.xlsx)
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Organized across Executive Summary, Data Quality & Profiling, ML Models & Risk, Business Insights & Segments, and full scored Customer Analytics rows.
                </p>
              </div>
              <button
                type="button"
                disabled={!activeDataset || generatingType !== null}
                onClick={() => handleGenerate('excel')}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {generatingType === 'excel' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
                {generatingType === 'excel' ? 'Generating Excel...' : 'Generate & Download Excel'}
              </button>
            </div>
          </div>
        </div>
      </ChartCard>

      {/* Persisted Report History */}
      <ChartCard
        title="Generated Report History"
        subtitle="Persisted PDF and Excel reports stored in SQLite and backend/reports/"
        loading={loadingHistory}
        empty={!reports.length}
        emptyMessage="No reports generated yet. Choose PDF or Excel above to generate your first executive report."
      >
        <DataTable
          keyField="id"
          rows={reports}
          columns={[
            { key: 'id', label: 'ID', render: (r) => `#${r.id}` },
            {
              key: 'report_type',
              label: 'Format',
              render: (r) => (
                <span
                  className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase ${
                    r.report_type === 'pdf'
                      ? 'bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300'
                      : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                  }`}
                >
                  {r.report_type}
                </span>
              ),
            },
            { key: 'title', label: 'Report Title', render: (r) => <span className="font-medium">{r.title}</span> },
            { key: 'dataset_name', label: 'Dataset' },
            { key: 'file_size_bytes', label: 'Size', align: 'right', render: (r) => formatBytes(r.file_size_bytes) },
            { key: 'created_at', label: 'Generated', render: (r) => <span className="text-xs">{formatDateTime(r.created_at)}</span> },
            {
              key: 'download',
              label: 'Action',
              render: (r) => (
                <button
                  type="button"
                  onClick={() => apiClient.downloadReportFile(r.id, r.filename)}
                  className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 dark:border-indigo-500/40 px-2.5 py-1 text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/10"
                >
                  <Download className="h-3.5 w-3.5" /> Download
                </button>
              ),
            },
          ]}
        />
      </ChartCard>
    </div>
  )
}
