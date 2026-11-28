import { useEffect, useState } from 'react'
import { Award, BrainCircuit, CheckCircle2, Play } from 'lucide-react'
import { apiClient, extractApiError } from '../services/apiClient'
import { usePlatform } from '../context/PlatformContext'
import PageHeader from '../components/layout/PageHeader'
import KpiCard from '../components/common/KpiCard'
import ChartCard from '../components/common/ChartCard'
import DataTable from '../components/common/DataTable'
import { AlertBanner } from '../components/common/FeedbackStates'
import {
  ConfusionMatrixChart,
  CurveComparisonChart,
  FeatureImportanceChart,
} from '../components/charts/ChurnCharts'
import { formatDateTime, formatMetricScore } from '../utils/formatters'

export default function MachineLearningPage() {
  const { activeDataset, models, activeModel, refreshPlatform, switchActiveModel } = usePlatform()

  const [trainConfig, setTrainConfig] = useState({
    test_size: 0.2,
    class_weight_mode: 'balanced',
    selection_metric: 'roc_auc',
    algorithms: ['logistic_regression', 'random_forest', 'gradient_boosting'],
  })
  const [training, setTraining] = useState(false)
  const [selectedRunId, setSelectedRunId] = useState(null)
  const [selectedDetails, setSelectedDetails] = useState(null)
  const [batchModels, setBatchModels] = useState([])
  const [loadingDetails, setLoadingDetails] = useState(false)
  const [feedback, setFeedback] = useState(null)

  useEffect(() => {
    if (activeModel && !selectedRunId) {
      setSelectedRunId(activeModel.run_id)
    } else if (!activeModel && models.length > 0 && !selectedRunId) {
      setSelectedRunId(models[0].run_id)
    }
  }, [activeModel, models, selectedRunId])

  useEffect(() => {
    let cancelled = false
    async function loadModelDetails() {
      if (!selectedRunId) {
        setSelectedDetails(null)
        setBatchModels([])
        return
      }
      setLoadingDetails(true)
      try {
        const detail = await apiClient.getModelDetails(selectedRunId)
        if (cancelled) return
        setSelectedDetails(detail)

        if (detail.training_batch_id) {
          const comp = await apiClient.getBatchComparison(detail.training_batch_id)
          if (!cancelled) setBatchModels(comp.models || [detail])
        } else {
          setBatchModels([detail])
        }
      } catch (err) {
        if (!cancelled) setFeedback({ variant: 'error', message: extractApiError(err) })
      } finally {
        if (!cancelled) setLoadingDetails(false)
      }
    }
    loadModelDetails()
    return () => {
      cancelled = true
    }
  }, [selectedRunId])

  const toggleAlgo = (algo) => {
    setTrainConfig((prev) => {
      const exists = prev.algorithms.includes(algo)
      const next = exists ? prev.algorithms.filter((a) => a !== algo) : [...prev.algorithms, algo]
      return { ...prev, algorithms: next.length ? next : [algo] }
    })
  }

  const handleTrain = async (e) => {
    e.preventDefault()
    setTraining(true)
    setFeedback(null)
    try {
      const res = await apiClient.trainModels({
        dataset_id: activeDataset?.id || null,
        test_size: Number(trainConfig.test_size),
        random_state: 42,
        algorithms: trainConfig.algorithms,
        class_weight_mode: trainConfig.class_weight_mode,
        selection_metric: trainConfig.selection_metric,
        activate_best_model: true,
      })
      await refreshPlatform()
      setSelectedRunId(res.best_model_run_id)
      setBatchModels(res.models || [])
      setFeedback({
        variant: 'success',
        message: `Training complete (${res.training_batch_id}). Best model: ${res.best_display_name} (Run #${res.best_model_run_id}).`,
      })
    } catch (err) {
      setFeedback({ variant: 'error', message: extractApiError(err, 'Model training failed.') })
    } finally {
      setTraining(false)
    }
  }

  const metrics = selectedDetails?.metrics

  return (
    <div className="space-y-6">
      <PageHeader
        title="Machine Learning Workbench"
        subtitle="Train, compare, and inspect stratified zero-leakage churn classifiers with ROC/PR curves, confusion matrices, and explainability."
        badge={
          activeModel ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 dark:bg-emerald-500/20 px-3 py-0.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
              <Award className="h-3.5 w-3.5" /> Active: {activeModel.display_name} (#{activeModel.run_id})
            </span>
          ) : null
        }
      />

      {feedback && <AlertBanner variant={feedback.variant} message={feedback.message} />}

      {/* Training Config & Best Model Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <ChartCard
          title="Train & Compare Models"
          subtitle="Preprocessing fits strictly on X_train after stratified split"
          className="lg:col-span-5"
        >
          <form onSubmit={handleTrain} className="space-y-4">
            <div className="space-y-1.5">
              <p className="text-xs font-medium text-slate-600 dark:text-slate-400">Algorithms to Train</p>
              <div className="grid grid-cols-1 gap-2 text-xs">
                {[
                  ['logistic_regression', 'Logistic Regression (Linear Interpretable)'],
                  ['random_forest', 'Random Forest (Bagged Trees)'],
                  ['gradient_boosting', 'Gradient Boosting (Boosted Trees)'],
                ].map(([id, label]) => (
                  <label key={id} className="flex items-center gap-2.5 rounded-xl border border-slate-200 dark:border-slate-700 px-3 py-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={trainConfig.algorithms.includes(id)}
                      onChange={() => toggleAlgo(id)}
                      className="rounded border-slate-300 text-indigo-600"
                    />
                    <span className="font-medium">{label}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="block text-[11px] font-medium text-slate-500 mb-1">Test Split</label>
                <select
                  value={trainConfig.test_size}
                  onChange={(e) => setTrainConfig({ ...trainConfig, test_size: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs font-medium"
                >
                  <option value={0.15}>15% Test</option>
                  <option value={0.2}>20% Test</option>
                  <option value={0.25}>25% Test</option>
                  <option value={0.3}>30% Test</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-500 mb-1">Class Balance</label>
                <select
                  value={trainConfig.class_weight_mode}
                  onChange={(e) => setTrainConfig({ ...trainConfig, class_weight_mode: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs font-medium"
                >
                  <option value="balanced">Balanced</option>
                  <option value="none">Unweighted</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-500 mb-1">Select By</label>
                <select
                  value={trainConfig.selection_metric}
                  onChange={(e) => setTrainConfig({ ...trainConfig, selection_metric: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-2.5 py-2 text-xs font-medium"
                >
                  <option value="roc_auc">ROC-AUC</option>
                  <option value="f1_score">F1-Score</option>
                  <option value="recall">Recall</option>
                  <option value="composite">Composite</option>
                </select>
              </div>
            </div>

            <button
              type="submit"
              disabled={training || !activeDataset}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {training ? 'Training & Evaluating Models...' : 'Train & Compare Models'}
            </button>
          </form>
        </ChartCard>

        <ChartCard
          title="Batch Model Comparison"
          subtitle="Click any model row to inspect its confusion matrix, feature importance, and curves"
          empty={!batchModels.length}
          emptyMessage="Train models to view side-by-side hold-out test metrics."
          className="lg:col-span-7"
        >
          <DataTable
            keyField="run_id"
            rows={batchModels}
            onRowClick={(row) => setSelectedRunId(row.run_id)}
            columns={[
              {
                key: 'display_name',
                label: 'Algorithm',
                render: (m) => (
                  <div>
                    <p className="font-semibold">{m.display_name}</p>
                    <p className="text-[11px] text-slate-400">Run #{m.run_id}</p>
                  </div>
                ),
              },
              { key: 'roc_auc', label: 'ROC-AUC', align: 'right', render: (m) => <span className="font-semibold text-indigo-600 dark:text-indigo-400">{formatMetricScore(m.metrics.roc_auc)}</span> },
              { key: 'f1', label: 'F1', align: 'right', render: (m) => formatMetricScore(m.metrics.f1_score) },
              { key: 'recall', label: 'Recall', align: 'right', render: (m) => formatMetricScore(m.metrics.recall) },
              { key: 'precision', label: 'Precision', align: 'right', render: (m) => formatMetricScore(m.metrics.precision) },
              { key: 'accuracy', label: 'Accuracy', align: 'right', render: (m) => formatMetricScore(m.metrics.accuracy) },
              {
                key: 'active',
                label: 'Status',
                render: (m) =>
                  m.is_active ? (
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Active
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        switchActiveModel(m.run_id)
                      }}
                      className="rounded-lg border border-indigo-200 dark:border-indigo-500/40 px-2.5 py-1 text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/10"
                    >
                      Activate
                    </button>
                  ),
              },
            ]}
          />
        </ChartCard>
      </div>

      {/* Selected Model Metrics */}
      {selectedDetails && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
            <KpiCard title="ROC-AUC" value={formatMetricScore(metrics?.roc_auc)} accent="indigo" icon={BrainCircuit} loading={loadingDetails} />
            <KpiCard title="PR-AUC" value={formatMetricScore(metrics?.pr_auc)} accent="sky" loading={loadingDetails} />
            <KpiCard title="F1-Score" value={formatMetricScore(metrics?.f1_score)} accent="emerald" loading={loadingDetails} />
            <KpiCard title="Recall" value={formatMetricScore(metrics?.recall)} accent="amber" loading={loadingDetails} />
            <KpiCard title="Precision" value={formatMetricScore(metrics?.precision)} accent="slate" loading={loadingDetails} />
            <KpiCard title="Accuracy" value={formatMetricScore(metrics?.accuracy)} accent="slate" loading={loadingDetails} />
          </div>

          {/* Curves */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <ChartCard
              title="ROC Curve Comparison"
              subtitle="True Positive Rate vs. False Positive Rate on hold-out test set"
              loading={loadingDetails}
            >
              <CurveComparisonChart
                models={batchModels}
                curveKey="roc_curve"
                xTitle="False Positive Rate"
                yTitle="True Positive Rate"
                diagonal
              />
            </ChartCard>

            <ChartCard
              title="Precision-Recall Curve Comparison"
              subtitle="Evaluates minority churn class trade-offs across probability thresholds"
              loading={loadingDetails}
            >
              <CurveComparisonChart
                models={batchModels}
                curveKey="pr_curve"
                xTitle="Recall"
                yTitle="Precision"
              />
            </ChartCard>
          </div>

          {/* Confusion Matrix & Feature Importance */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <ChartCard
              title={`Confusion Matrix — ${selectedDetails.display_name}`}
              subtitle={`Test set: ${selectedDetails.test_samples} customers (${selectedDetails.balancing_strategy})`}
              loading={loadingDetails}
              className="lg:col-span-5"
            >
              <ConfusionMatrixChart cm={selectedDetails.confusion_matrix} height={340} />
            </ChartCard>

            <ChartCard
              title={`Top Feature Drivers — ${selectedDetails.display_name}`}
              subtitle="Red increases churn likelihood • Green decreases churn likelihood"
              loading={loadingDetails}
              className="lg:col-span-7"
            >
              <FeatureImportanceChart items={selectedDetails.feature_importance} height={360} />
            </ChartCard>
          </div>
        </>
      )}

      {/* Full Model History */}
      <ChartCard title="Persisted Model Training History" subtitle="All model artifacts saved in SQLite & backend/models/" empty={!models.length}>
        <DataTable
          keyField="run_id"
          rows={models}
          onRowClick={(row) => setSelectedRunId(row.run_id)}
          columns={[
            { key: 'run_id', label: 'Run', render: (m) => `#${m.run_id}` },
            { key: 'display_name', label: 'Model' },
            { key: 'dataset_name', label: 'Dataset' },
            { key: 'roc_auc', label: 'ROC-AUC', align: 'right', render: (m) => formatMetricScore(m.metrics?.roc_auc) },
            { key: 'f1_score', label: 'F1', align: 'right', render: (m) => formatMetricScore(m.metrics?.f1_score) },
            { key: 'recall', label: 'Recall', align: 'right', render: (m) => formatMetricScore(m.metrics?.recall) },
            { key: 'created_at', label: 'Trained', render: (m) => <span className="text-xs">{formatDateTime(m.created_at)}</span> },
            {
              key: 'action',
              label: 'Active',
              render: (m) =>
                m.is_active ? (
                  <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400">Active</span>
                ) : (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation()
                      switchActiveModel(m.run_id)
                    }}
                    className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                  >
                    Activate
                  </button>
                ),
            },
          ]}
        />
      </ChartCard>
    </div>
  )
}
