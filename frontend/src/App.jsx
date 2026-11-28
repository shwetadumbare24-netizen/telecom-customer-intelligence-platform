import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from './context/ThemeContext'
import { PlatformProvider } from './context/PlatformContext'
import AppShell from './components/layout/AppShell'
import OverviewPage from './pages/OverviewPage'
import DataManagementPage from './pages/DataManagementPage'
import QualityCleaningPage from './pages/QualityCleaningPage'
import EdaPage from './pages/EdaPage'
import MachineLearningPage from './pages/MachineLearningPage'
import CustomerExplorerPage from './pages/CustomerExplorerPage'
import ChurnPredictionPage from './pages/ChurnPredictionPage'
import BusinessInsightsPage from './pages/BusinessInsightsPage'
import ReportsPage from './pages/ReportsPage'

export default function App() {
  return (
    <ThemeProvider>
      <PlatformProvider>
        <BrowserRouter>
          <AppShell>
            <Routes>
              <Route path="/" element={<OverviewPage />} />
              <Route path="/datasets" element={<DataManagementPage />} />
              <Route path="/quality" element={<QualityCleaningPage />} />
              <Route path="/eda" element={<EdaPage />} />
              <Route path="/ml" element={<MachineLearningPage />} />
              <Route path="/customers" element={<CustomerExplorerPage />} />
              <Route path="/predict" element={<ChurnPredictionPage />} />
              <Route path="/insights" element={<BusinessInsightsPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AppShell>
        </BrowserRouter>
      </PlatformProvider>
    </ThemeProvider>
  )
}
