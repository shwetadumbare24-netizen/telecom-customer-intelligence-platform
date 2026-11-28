import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { apiClient, extractApiError } from '../services/apiClient'

const PlatformContext = createContext(null)

export function PlatformProvider({ children }) {
  const [health, setHealth] = useState(null)
  const [datasets, setDatasets] = useState([])
  const [activeDataset, setActiveDataset] = useState(null)
  const [models, setModels] = useState([])
  const [activeModel, setActiveModel] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const refreshPlatform = useCallback(async () => {
    try {
      setError(null)
      const [healthRes, dsRes, modelRes] = await Promise.all([
        apiClient.getHealth(),
        apiClient.listDatasets(),
        apiClient.listModels(null, 30),
      ])
      setHealth(healthRes)
      setDatasets(dsRes.datasets || [])
      const activeDs = (dsRes.datasets || []).find((d) => d.id === dsRes.active_dataset_id) || null
      setActiveDataset(activeDs)

      setModels(modelRes.models || [])
      const activeM = (modelRes.models || []).find((m) => m.run_id === modelRes.active_model_run_id) || null
      setActiveModel(activeM)
    } catch (err) {
      setError(extractApiError(err, 'Unable to connect to the FastAPI backend.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshPlatform()
  }, [refreshPlatform])

  const switchActiveDataset = useCallback(
    async (datasetId) => {
      await apiClient.activateDataset(datasetId)
      await refreshPlatform()
    },
    [refreshPlatform]
  )

  const switchActiveModel = useCallback(
    async (runId) => {
      await apiClient.activateModel(runId)
      await refreshPlatform()
    },
    [refreshPlatform]
  )

  return (
    <PlatformContext.Provider
      value={{
        health,
        datasets,
        activeDataset,
        models,
        activeModel,
        loading,
        error,
        refreshPlatform,
        switchActiveDataset,
        switchActiveModel,
      }}
    >
      {children}
    </PlatformContext.Provider>
  )
}

export function usePlatform() {
  const ctx = useContext(PlatformContext)
  if (!ctx) throw new Error('usePlatform must be used within PlatformProvider')
  return ctx
}
