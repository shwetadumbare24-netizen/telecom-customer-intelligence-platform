import axios from 'axios'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

const http = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
})

export function extractApiError(error, fallback = 'An unexpected server error occurred.') {
  if (error?.response?.data) {
    const data = error.response.data
    if (typeof data.detail === 'string') return data.detail
    if (Array.isArray(data.detail)) {
      return data.detail.map((item) => item.msg || JSON.stringify(item)).join('; ')
    }
    if (typeof data.message === 'string') return data.message
  }
  if (error?.message) return error.message
  return fallback
}

function cleanParams(params = {}) {
  const result = {}
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      result[key] = value
    }
  })
  return result
}

export const apiClient = {
  // Health & Datasets
  async getHealth() {
    const { data } = await http.get('/api/health')
    return data
  },

  async listDatasets() {
    const { data } = await http.get('/api/datasets')
    return data
  },

  async getDefaultStatus() {
    const { data } = await http.get('/api/datasets/default-status')
    return data
  },

  async scanRawDataset() {
    const { data } = await http.post('/api/datasets/scan-raw')
    return data
  },

  async uploadDataset(file, { name, activate = true } = {}) {
    const formData = new FormData()
    formData.append('file', file)
    if (name && name.trim()) formData.append('name', name.trim())
    formData.append('activate', String(activate))
    const { data } = await http.post('/api/datasets/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return data
  },

  async activateDataset(datasetId) {
    const { data } = await http.post(`/api/datasets/${datasetId}/activate`)
    return data
  },

  async getDatasetColumns(datasetId) {
    const { data } = await http.get(`/api/datasets/${datasetId}/columns`)
    return data
  },

  async previewDataset(datasetId, { page = 1, pageSize = 25 } = {}) {
    const { data } = await http.get(`/api/datasets/${datasetId}/preview`, {
      params: { page, page_size: pageSize },
    })
    return data
  },

  // Validation & Cleaning
  async runValidation(datasetId = null) {
    const { data } = await http.post('/api/validation/run', { dataset_id: datasetId })
    return data
  },

  async getLatestValidation(datasetId = null, autoRun = false) {
    const { data } = await http.get('/api/validation/latest', {
      params: cleanParams({
        dataset_id: datasetId,
        auto_run: autoRun ? true : undefined,
      }),
    })
    return data
  },

  async getValidationHistory(datasetId = null, limit = 20) {
    const { data } = await http.get('/api/validation/history', {
      params: cleanParams({ dataset_id: datasetId, limit }),
    })
    return data
  },

  async getValidationRun(runId) {
    const { data } = await http.get(`/api/validation/runs/${runId}`)
    return data
  },

  async runCleaning(datasetId = null, options = {}) {
    const { data } = await http.post('/api/cleaning/run', {
      dataset_id: datasetId,
      options,
    })
    return data
  },

  async getCleaningHistory(datasetId = null, limit = 20) {
    const { data } = await http.get('/api/cleaning/history', {
      params: cleanParams({ dataset_id: datasetId, limit }),
    })
    return data
  },

  getDatasetDownloadUrl(datasetId, format = 'csv') {
    return `${API_BASE_URL}/api/cleaning/datasets/${datasetId}/download?format=${encodeURIComponent(format)}`
  },

  async downloadDatasetFile(datasetId, format = 'csv', fallbackName = `dataset_${datasetId}.${format}`) {
    const response = await http.get(`/api/cleaning/datasets/${datasetId}/download`, {
      params: { format },
      responseType: 'blob',
    })
    const disposition = response.headers['content-disposition'] || ''
    const match = disposition.match(/filename="?([^"]+)"?/)
    const filename = match ? match[1] : fallbackName

    const blobUrl = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = blobUrl
    link.setAttribute('download', filename)
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(blobUrl)
  },

  // Analytics & EDA
  async getOverview(params = {}) {
    const { data } = await http.get('/api/analytics/overview', { params: cleanParams(params) })
    return data
  },

  async getCategoricalEda(params = {}) {
    const { data } = await http.get('/api/analytics/eda/categorical', { params: cleanParams(params) })
    return data
  },

  async getDistributionEda(params = {}) {
    const { data } = await http.get('/api/analytics/eda/distributions', { params: cleanParams(params) })
    return data
  },

  async getServiceEda(params = {}) {
    const { data } = await http.get('/api/analytics/eda/services', { params: cleanParams(params) })
    return data
  },

  async getCorrelationEda(params = {}) {
    const { data } = await http.get('/api/analytics/eda/correlations', { params: cleanParams(params) })
    return data
  },

  async getBusinessInsights(params = {}) {
    const { data } = await http.get('/api/analytics/insights', { params: cleanParams(params) })
    return data
  },

  async getConsolidatedAnalytics(params = {}) {
    const { data } = await http.get('/api/analytics/consolidated', { params: cleanParams(params) })
    return data
  },

  // Machine Learning & Prediction
  async trainModels(payload) {
    const { data } = await http.post('/api/ml/train', payload)
    return data
  },

  async listModels(datasetId = null, limit = 30) {
    const { data } = await http.get('/api/ml/models', {
      params: cleanParams({ dataset_id: datasetId, limit }),
    })
    return data
  },

  async getActiveModel() {
    const { data } = await http.get('/api/ml/models/active')
    return data
  },

  async getModelDetails(runId) {
    const { data } = await http.get(`/api/ml/models/${runId}`)
    return data
  },

  async activateModel(runId) {
    const { data } = await http.post(`/api/ml/models/${runId}/activate`)
    return data
  },

  async getBatchComparison(batchId) {
    const { data } = await http.get(`/api/ml/comparison/${batchId}`)
    return data
  },

  async getModelFeatureImportance(runId = null) {
    const url = runId ? `/api/ml/models/${runId}/feature-importance` : '/api/ml/feature-importance'
    const { data } = await http.get(url)
    return data
  },

  async predictSingle(customer, modelRunId = null) {
    const { data } = await http.post('/api/ml/predict/single', {
      model_run_id: modelRunId,
      customer,
    })
    return data
  },

  async predictBulk(customers, modelRunId = null) {
    const { data } = await http.post('/api/ml/predict/bulk', {
      model_run_id: modelRunId,
      customers,
    })
    return data
  },

  async getCustomerRiskSummary(params = {}) {
    const { data } = await http.get('/api/ml/risk-summary', { params: cleanParams(params) })
    return data
  },

  // Customer Explorer
  async listCustomers(params = {}) {
    const { data } = await http.get('/api/customers', { params: cleanParams(params) })
    return data
  },

  async getCustomerDetail(customerId, params = {}) {
    const { data } = await http.get(`/api/customers/${encodeURIComponent(customerId)}`, {
      params: cleanParams(params),
    })
    return data
  },

  // Reports & Exports
  async generateReport(payload) {
    const { data } = await http.post('/api/reports/generate', payload)
    return data
  },

  async listReports(datasetId = null, limit = 30) {
    const { data } = await http.get('/api/reports', {
      params: cleanParams({ dataset_id: datasetId, limit }),
    })
    return data
  },

  async downloadReportFile(reportId, fallbackName = `report_${reportId}`) {
    const response = await http.get(`/api/reports/${reportId}/download`, {
      responseType: 'blob',
    })
    const disposition = response.headers['content-disposition'] || ''
    const match = disposition.match(/filename="?([^"]+)"?/)
    const filename = match ? match[1] : fallbackName

    const blobUrl = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = blobUrl
    link.setAttribute('download', filename)
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(blobUrl)
  },
}
