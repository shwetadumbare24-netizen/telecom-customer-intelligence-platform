import { useState } from 'react'
import { FileSpreadsheet, FileText, Loader2 } from 'lucide-react'
import { apiClient, extractApiError } from '../../services/apiClient'
import { usePlatform } from '../../context/PlatformContext'

export default function ReportExportButtons({ onSuccess, onError }) {
  const { activeDataset, activeModel } = usePlatform()
  const [busyType, setBusyType] = useState(null)

  const handleExport = async (reportType) => {
    if (!activeDataset) return
    setBusyType(reportType)
    if (onError) onError(null)
    try {
      const meta = await apiClient.generateReport({
        report_type: reportType,
        dataset_id: activeDataset.id,
        model_run_id: activeModel?.run_id || null,
      })
      await apiClient.downloadReportFile(meta.id, meta.filename)
      if (onSuccess) onSuccess(`Generated and downloaded ${meta.filename}`)
    } catch (err) {
      if (onError) onError(extractApiError(err, `Failed to export ${reportType.toUpperCase()} report.`))
    } finally {
      setBusyType(null)
    }
  }

  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        disabled={!activeDataset || busyType !== null}
        onClick={() => handleExport('pdf')}
        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50"
      >
        {busyType === 'pdf' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileText className="h-3.5 w-3.5 text-rose-600" />}
        Download PDF
      </button>
      <button
        type="button"
        disabled={!activeDataset || busyType !== null}
        onClick={() => handleExport('excel')}
        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50"
      >
        {busyType === 'excel' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />}
        Download Excel
      </button>
    </div>
  )
}
