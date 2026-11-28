import { useState } from 'react'
import Sidebar from './Sidebar'
import TopBar from './TopBar'
import { usePlatform } from '../../context/PlatformContext'
import { AlertBanner } from '../common/FeedbackStates'

export default function AppShell({ children }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const { error, refreshPlatform } = usePlatform()

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-[#090d16] text-slate-900 dark:text-slate-100">
      <Sidebar mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="flex flex-1 flex-col min-w-0">
        <TopBar onOpenMobileNav={() => setMobileOpen(true)} />
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1600px] w-full mx-auto space-y-6">
          {error && (
            <AlertBanner
              variant="error"
              title="Backend Connection Error"
              message={error}
              actionLabel="Retry Connection"
              onAction={refreshPlatform}
            />
          )}
          {children}
        </main>
      </div>
    </div>
  )
}
