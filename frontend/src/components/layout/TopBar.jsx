import { Menu, Moon, RefreshCw, Sun } from 'lucide-react'
import { useTheme } from '../../context/ThemeContext'
import { usePlatform } from '../../context/PlatformContext'
import { formatNumber } from '../../utils/formatters'

export default function TopBar({ onOpenMobileNav }) {
  const { theme, toggleTheme } = useTheme()
  const { datasets, activeDataset, activeModel, switchActiveDataset, refreshPlatform, loading } = usePlatform()

  return (
    <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-slate-200 dark:border-slate-800 bg-white/85 dark:bg-slate-900/85 backdrop-blur-md px-4 sm:px-6 py-3">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileNav}
          className="lg:hidden rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Active Dataset Quick Switcher */}
        <div className="flex items-center gap-2 min-w-0">
          <label htmlFor="active-dataset-select" className="hidden sm:inline text-xs font-medium text-slate-500 dark:text-slate-400">
            Active Dataset:
          </label>
          <select
            id="active-dataset-select"
            value={activeDataset?.id || ''}
            onChange={(e) => e.target.value && switchActiveDataset(Number(e.target.value))}
            disabled={datasets.length === 0}
            className="max-w-[220px] sm:max-w-xs truncate rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            {datasets.length === 0 ? (
              <option value="">No datasets registered</option>
            ) : (
              datasets.map((ds) => (
                <option key={ds.id} value={ds.id}>
                  [{ds.stage.toUpperCase()}] {ds.name} ({formatNumber(ds.row_count)} rows)
                </option>
              ))
            )}
          </select>

          {activeDataset?.data_quality_score !== null && activeDataset?.data_quality_score !== undefined && (
            <span className="hidden md:inline-flex items-center rounded-full bg-emerald-50 dark:bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-500/30">
              Quality: {activeDataset.data_quality_score.toFixed(1)}/100
            </span>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2">
        {activeModel && (
          <span className="hidden xl:inline-flex items-center gap-1.5 rounded-full bg-indigo-50 dark:bg-indigo-500/15 px-3 py-1 text-xs font-medium text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-500/30">
            Model: {activeModel.display_name} (AUC {activeModel.metrics?.roc_auc?.toFixed(3)})
          </span>
        )}

        <button
          type="button"
          onClick={refreshPlatform}
          title="Refresh workspace metadata"
          className="rounded-lg border border-slate-200 dark:border-slate-700 p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
        </button>

        <button
          type="button"
          onClick={toggleTheme}
          title={theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'}
          className="rounded-lg border border-slate-200 dark:border-slate-700 p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
        >
          {theme === 'light' ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
        </button>
      </div>
    </header>
  )
}
