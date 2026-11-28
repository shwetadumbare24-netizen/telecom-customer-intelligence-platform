import { useEffect, useState } from 'react'
import { CheckCircle2, Database, FileSpreadsheet, FolderSearch, Upload } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner, PaginationBar } from '../components/common/FeedbackStates'
import { StageBadge } from '../components/common/Badges'
import { formatBytes, formatDateTime, formatNumber } from '../utils/formatters'

export default function DataManagementPage() {
  const { datasets, activeDataset, refreshPlatform, switchActiveDataset } = usePlatform()
  const [selectedId, setSelectedId] = useState(null)
  const [preview, setPreview] = useState(null)
  const [columnsInfo, setColumnsInfo] = useState(null)
  const [page, setPage] = useState(1)
  const [loadingPreview, setLoadingPreview] = useState(false)

  // Upload state
  const [file, setFile] = useState(null)
  const [customName, setCustomName] = useState('')
  const [activateOnUpload, setActivateOnUpload] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [scanning, setScanning] = useState(false)
  const [feedback, setFeedback] = useState(null)

  useEffect(() => {
    if (activeDataset && !selectedId) {
      setSelectedId(activeDataset.id)
    }
  }, [activeDataset, selectedId])

  useEffect(() => {
    let cancelled = false
    async function loadDetails() {
      if (!selectedId) return
      setLoadingPreview(true)
      try {
        const [prevRes, colRes] = await Promise.all([
          apiClient.previewDataset(selectedId, { page, pageSize: 15 }),
          apiClient.getDatasetColumns(selectedId),
        ])
        if (!cancelled) {
          setPreview(prevRes)
          setColumnsInfo(colRes)
        }
      } catch (err) {
        if (!cancelled) {
          setFeedback({ variant: 'error', message: extractApiError(err) })
        }
      } finally {
        if (!cancelled) setLoadingPreview(false)
      }
    }
    loadDetails()
    return () => {
      cancelled = true
    }
  }, [selectedId, page])

  const handleUpload = async (e) => {
    e.preventDefault()
    if (!file) {
      setFeedback({ variant: 'warning', message: 'Please choose a CSV or Excel file to upload.' })
      return
    }
    setUploading(true)
    setFeedback(null)
    try {
      const res = await apiClient.uploadDataset(file, {
        name: customName,
        activate: activateOnUpload,
      })
      await refreshPlatform()
      setSelectedId(res.dataset.id)
      setPage(1)
      setFile(null)
      setCustomName('')
      setFeedback({
        variant: 'success',
        message: `${res.message}${res.warnings?.length ? ` Note: ${res.warnings.join(' ')}` : ''}`,
      })
    } catch (err) {
      setFeedback({ variant: 'error', message: extractApiError(err, 'Dataset upload failed.') })
    } finally {
      setUploading(false)
    }
  }

  const handleScanRaw = async () => {
    setScanning(true)
    setFeedback(null)
    try {
      const res = await apiClient.scanRawDataset()
      await refreshPlatform()
      if (res.dataset) {
        setSelectedId(res.dataset.id)
        setPage(1)
      }
      setFeedback({
        variant: res.available ? 'success' : 'warning',
        message: res.message,
      })
    } catch (err) {
      setFeedback({ variant: 'error', message: extractApiError(err) })
    } finally {
      setScanning(false)
    }
  }

  const previewColumns = (preview?.columns || []).map((col) => ({
    key: col,
    label: col,
    render: (row) => {
      const val = row[col]
      if (val === null || val === undefined) return <span className="text-slate-400 italic">null</span>
      if (typeof val === 'string' && val.trim() === '') return <span className="rounded bg-amber-100 dark:bg-amber-500/20 px-1.5 py-0.5 text-[11px] text-amber-700 dark:text-amber-300 font-mono">whitespace</span>
      return String(val)
    },
  }))

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Management"
        subtitle="Manage registered raw and cleaned datasets, upload CSV/Excel files, and inspect schemas and row previews."
        actions={
          <button
            type="button"
            onClick={handleScanRaw}
            disabled={scanning}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-50"
          >
            <FolderSearch className="h-4 w-4" />
            {scanning ? 'Scanning data/raw/...' : 'Scan Raw Folder'}
          </button>
        }
      />

      {feedback && <AlertBanner variant={feedback.variant} message={feedback.message} />}

      {/* Upload & Dataset Registry */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <ChartCard
          title="Upload Dataset"
          subtitle="Supports .csv, .xlsx, and .xls up to 50 MB"
          className="lg:col-span-4"
        >
          <form onSubmit={handleUpload} className="space-y-4">
            <label className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/40 p-6 text-center cursor-pointer hover:border-indigo-400 transition-colors">
              <Upload className="h-7 w-7 text-indigo-600 dark:text-indigo-400 mb-2" />
              <span className="text-sm font-medium text-slate-700 dark:text-slate-200">
                {file ? file.name : 'Click to select CSV or Excel file'}
              </span>
              <span className="text-xs text-slate-400 mt-1">
                {file ? formatBytes(file.size) : 'Original raw datasets are never modified'}
              </span>
              <input
                type="file"
                accept=".csv,.xlsx,.xls"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>

            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-1">
                Dataset Label (optional)
              </label>
              <input
                type="text"
                value={customName}
                onChange={(e) => setCustomName(e.target.value)}
                placeholder="e.g., Q4 Telecom Export"
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={activateOnUpload}
                onChange={(e) => setActivateOnUpload(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Set as active workspace dataset immediately
            </label>

            <button
              type="submit"
              disabled={uploading || !file}
              className="w-full rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50 transition-colors"
            >
              {uploading ? 'Uploading & Validating...' : 'Upload Dataset'}
            </button>
          </form>
        </ChartCard>

        <ChartCard
          title="Registered Datasets"
          subtitle="Select any dataset to inspect its preview or activate it across the platform"
          empty={!datasets.length}
          emptyMessage="No datasets registered yet. Scan data/raw/ or upload a CSV/Excel file."
          className="lg:col-span-8"
        >
          <DataTable
            keyField="id"
            rows={datasets}
            onRowClick={(row) => {
              setSelectedId(row.id)
              setPage(1)
            }}
            columns={[
              {
                key: 'name',
                label: 'Dataset',
                render: (r) => (
                  <div className="flex items-center gap-2">
                    <Database className="h-4 w-4 text-slate-400 shrink-0" />
                    <div>
                      <p className="font-semibold text-slate-900 dark:text-slate-100">{r.name}</p>
                      <p className="text-xs text-slate-400 font-mono">{r.filename}</p>
                    </div>
                  </div>
                ),
              },
              { key: 'stage', label: 'Stage', render: (r) => <StageBadge stage={r.stage} /> },
              { key: 'row_count', label: 'Rows', align: 'right', render: (r) => formatNumber(r.row_count) },
              { key: 'column_count', label: 'Cols', align: 'right' },
              {
                key: 'data_quality_score',
                label: 'Quality',
                align: 'right',
                render: (r) => (r.data_quality_score !== null ? `${r.data_quality_score.toFixed(1)}/100` : '—'),
              },
              { key: 'created_at', label: 'Registered', render: (r) => <span className="text-xs">{formatDateTime(r.created_at)}</span> },
              {
                key: 'actions',
                label: 'Status',
                render: (r) =>
                  r.is_active ? (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                      <CheckCircle2 className="h-4 w-4" /> Active
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        switchActiveDataset(r.id)
                      }}
                      className="rounded-lg border border-indigo-200 dark:border-indigo-500/40 bg-indigo-50 dark:bg-indigo-500/10 px-2.5 py-1 text-xs font-semibold text-indigo-700 dark:text-indigo-300 hover:bg-indigo-100"
                    >
                      Activate
                    </button>
                  ),
              },
            ]}
          />
        </ChartCard>
      </div>

      {/* Column Metadata */}
      <ChartCard
        title={`Column Schema (${columnsInfo?.dataset_name || 'Select a dataset'})`}
        subtitle={
          columnsInfo
            ? `${formatNumber(columnsInfo.row_count)} rows × ${columnsInfo.column_count} columns • Telco Schema: ${
                columnsInfo.is_telco_schema ? 'Verified (21/21)' : 'Custom'
              }`
            : ''
        }
        loading={loadingPreview}
        empty={!columnsInfo}
      >
        {columnsInfo && (
          <DataTable
            keyField="name"
            rows={columnsInfo.columns}
            maxHeightClass="max-h-80 overflow-y-auto"
            columns={[
              { key: 'name', label: 'Column', render: (c) => <span className="font-mono font-semibold text-xs">{c.name}</span> },
              { key: 'pandas_dtype', label: 'Dtype', render: (c) => <span className="font-mono text-xs">{c.pandas_dtype}</span> },
              { key: 'inferred_type', label: 'Inferred Kind', render: (c) => <span className="capitalize text-xs font-medium">{c.inferred_type}</span> },
              { key: 'null_count', label: 'Nulls', align: 'right', render: (c) => formatNumber(c.null_count) },
              { key: 'unique_count', label: 'Unique', align: 'right', render: (c) => formatNumber(c.unique_count) },
              {
                key: 'sample_values',
                label: 'Sample Values',
                render: (c) => (
                  <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                    {(c.sample_values || []).slice(0, 3).join(', ')}
                  </span>
                ),
              },
            ]}
          />
        )}
      </ChartCard>

      {/* Dataset Preview Table */}
      <ChartCard
        title="Dataset Row Preview"
        subtitle="Paginated raw cell preview directly from disk"
        actions={<FileSpreadsheet className="h-4 w-4 text-slate-400" />}
        loading={loadingPreview}
        empty={!preview}
      >
        {preview && (
          <div className="space-y-3">
            <DataTable
              rows={preview.rows}
              columns={previewColumns}
              maxHeightClass="max-h-[420px] overflow-y-auto"
            />
            <PaginationBar
              page={preview.page}
              totalPages={preview.total_pages}
              totalItems={preview.total_rows}
              pageSize={preview.page_size}
              onPageChange={setPage}
            />
          </div>
        )}
      </ChartCard>
    </div>
  )
}
