export function RiskBadge({ level }) {
  const styles = {
    High: 'bg-rose-100 text-rose-800 border-rose-200 dark:bg-rose-500/20 dark:text-rose-300 dark:border-rose-500/30',
    Medium: 'bg-amber-100 text-amber-800 border-amber-200 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-500/30',
    Low: 'bg-emerald-100 text-emerald-800 border-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/30',
  }
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        styles[level] || 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'
      }`}
    >
      {level || 'N/A'}
    </span>
  )
}

export function SeverityBadge({ severity }) {
  const styles = {
    critical: 'bg-rose-100 text-rose-800 border-rose-200 dark:bg-rose-500/20 dark:text-rose-300 dark:border-rose-500/30',
    high: 'bg-orange-100 text-orange-800 border-orange-200 dark:bg-orange-500/20 dark:text-orange-300 dark:border-orange-500/30',
    medium: 'bg-amber-100 text-amber-800 border-amber-200 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-500/30',
    low: 'bg-sky-100 text-sky-800 border-sky-200 dark:bg-sky-500/20 dark:text-sky-300 dark:border-sky-500/30',
    info: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
  }
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase ${
        styles[severity] || styles.info
      }`}
    >
      {severity}
    </span>
  )
}

export function StageBadge({ stage }) {
  const isClean = stage === 'cleaned'
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase ${
        isClean
          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300'
          : 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300'
      }`}
    >
      {stage}
    </span>
  )
}

export function PriorityBadge({ priority }) {
  const styles = {
    P1: 'bg-rose-600 text-white',
    P2: 'bg-indigo-600 text-white',
    P3: 'bg-slate-600 text-white',
  }
  return (
    <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-bold ${styles[priority] || styles.P3}`}>
      {priority}
    </span>
  )
}

export function ChurnBadge({ churn }) {
  if (!churn) return <span className="text-slate-400">—</span>
  const isChurn = churn === 'Yes'
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${
        isChurn
          ? 'bg-rose-100 text-rose-700 dark:bg-rose-500/20 dark:text-rose-300'
          : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
      }`}
    >
      {isChurn ? 'Churned' : 'Retained'}
    </span>
  )
}
