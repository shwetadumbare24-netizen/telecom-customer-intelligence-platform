import { NavLink } from 'react-router-dom'
import {
  Activity,
  BarChart3,
  BrainCircuit,
  Database,
  FileText,
  LayoutDashboard,
  Lightbulb,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from 'lucide-react'
import { usePlatform } from '../../context/PlatformContext'

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/datasets', label: 'Data Management', icon: Database },
  { to: '/quality', label: 'Quality & Cleaning', icon: ShieldCheck },
  { to: '/eda', label: 'Exploratory Analysis', icon: BarChart3 },
  { to: '/ml', label: 'Machine Learning', icon: BrainCircuit },
  { to: '/customers', label: 'Customer Explorer', icon: Users },
  { to: '/predict', label: 'Churn Prediction', icon: Sparkles },
  { to: '/insights', label: 'Business Insights', icon: Lightbulb },
  { to: '/reports', label: 'Reports & Exports', icon: FileText },
]

export default function Sidebar({ mobileOpen, onClose }) {
  const { health, activeDataset, activeModel } = usePlatform()

  const navContent = (
    <div className="flex h-full flex-col bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800">
      {/* Brand Header */}
      <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 dark:border-slate-800">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm shadow-indigo-600/30">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-slate-900 dark:text-slate-100 leading-tight">
              TelecomIQ
            </p>
            <p className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
              Customer Intelligence
            </p>
          </div>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="lg:hidden rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        <p className="px-3 pb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
          Analytics Workspace
        </p>
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onClose}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-all ${
                isActive
                  ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300 shadow-xs'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/70 dark:hover:text-slate-100'
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      {/* Workspace Status Footer */}
      <div className="p-4 border-t border-slate-200 dark:border-slate-800 space-y-2.5 bg-slate-50/70 dark:bg-slate-900/60">
        <div className="flex items-center justify-between text-xs">
          <span className="text-slate-500 dark:text-slate-400">Backend API</span>
          <span className="inline-flex items-center gap-1.5 font-medium text-emerald-600 dark:text-emerald-400">
            <span className={`h-2 w-2 rounded-full ${health?.status === 'ok' ? 'bg-emerald-500' : 'bg-amber-500'}`} />
            {health?.status === 'ok' ? 'Connected' : 'Checking'}
          </span>
        </div>
        <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-950/60 p-2.5 text-xs space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-slate-400">Dataset</span>
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                activeDataset?.stage === 'cleaned'
                  ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                  : 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'
              }`}
            >
              {activeDataset?.stage || 'None'}
            </span>
          </div>
          <p className="truncate font-medium text-slate-700 dark:text-slate-200" title={activeDataset?.name}>
            {activeDataset?.name || 'No active dataset'}
          </p>
          <div className="flex items-center justify-between pt-1 border-t border-slate-100 dark:border-slate-800">
            <span className="text-slate-400">Active Model</span>
            <span className="font-medium text-indigo-600 dark:text-indigo-400 truncate max-w-[120px]">
              {activeModel?.display_name || 'Not trained'}
            </span>
          </div>
        </div>
      </div>
    </div>
  )

  return (
    <>
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block lg:w-64 lg:shrink-0">{navContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-xs" onClick={onClose} />
          <div className="relative w-72 max-w-[85vw] h-full z-10">{navContent}</div>
        </div>
      )}
    </>
  )
}
