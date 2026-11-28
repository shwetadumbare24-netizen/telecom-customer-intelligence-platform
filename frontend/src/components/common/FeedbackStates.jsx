import { AlertCircle, CheckCircle2, ChevronLeft, ChevronRight, Info, Loader2 } from 'lucide-react'

export function AlertBanner({ variant = 'info', title, message, actionLabel, onAction }) {
  const palette = {
    error: {
      wrap: 'border-rose-200 bg-rose-50 text-rose-900 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200',
      icon: AlertCircle,
      btn: 'bg-rose-600 hover:bg-rose-700 text-white',
    },
    warning: {
      wrap: 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200',
      icon: AlertCircle,
      btn: 'bg-amber-600 hover:bg-amber-700 text-white',
    },
    success: {
      wrap: 'border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200',
      icon: CheckCircle2,
      btn: 'bg-emerald-600 hover:bg-emerald-700 text-white',
    },
    info: {
      wrap: 'border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-200',
      icon: Info,
      btn: 'bg-sky-600 hover:bg-sky-700 text-white',
    },
  }
  const style = palette[variant] || palette.info
  const Icon = style.icon

  return (
    <div className={`flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border p-4 ${style.wrap}`}>
      <div className="flex items-start gap-3">
        <Icon className="h-5 w-5 shrink-0 mt-0.5" />
        <div className="text-sm space-y-0.5">
          {title && <p className="font-semibold">{title}</p>}
          {message && <p className="opacity-90">{message}</p>}
        </div>
      </div>
      {actionLabel && onAction && (
        <button
          type="button"
          onClick={onAction}
          className={`shrink-0 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${style.btn}`}
        >
          {actionLabel}
        </button>
      )}
    </div>
  )
}

export function LoadingSpinner({ label = 'Loading...' }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2.5 text-slate-500 dark:text-slate-400">
      <Loader2 className="h-6 w-6 animate-spin text-indigo-600 dark:text-indigo-400" />
      <span className="text-sm font-medium">{label}</span>
    </div>
  )
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900/50 p-10 text-center">
      {Icon && (
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
          <Icon className="h-6 w-6" />
        </div>
      )}
      <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
      {description && (
        <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-500 dark:text-slate-400">{description}</p>
      )}
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  )
}

export function PaginationBar({ page, totalPages, totalItems, pageSize, onPageChange }) {
  if (!totalPages || totalPages <= 1) {
    return (
      <div className="text-xs text-slate-500 dark:text-slate-400">
        Showing {totalItems} record(s)
      </div>
    )
  }

  const start = (page - 1) * pageSize + 1
  const end = Math.min(totalItems, page * pageSize)

  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2 text-xs text-slate-600 dark:text-slate-400">
      <span>
        Showing <strong className="text-slate-900 dark:text-slate-200">{start}–{end}</strong> of{' '}
        <strong className="text-slate-900 dark:text-slate-200">{totalItems}</strong>
      </span>
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1.5 font-medium hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 disabled:pointer-events-none"
        >
          <ChevronLeft className="h-3.5 w-3.5" /> Prev
        </button>
        <span className="px-2 font-medium">
          Page {page} / {totalPages}
        </span>
        <button
          type="button"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1.5 font-medium hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 disabled:pointer-events-none"
        >
          Next <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  )
}
