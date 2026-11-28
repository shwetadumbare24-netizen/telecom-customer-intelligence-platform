import PlotlyChart from './PlotlyChart'
import { useTheme } from '../../context/ThemeContext'

const COLORS = {
  retained: '#10b981',
  churned: '#f43f5e',
  indigo: '#4f46e5',
  sky: '#0ea5e9',
  amber: '#f59e0b',
}

export function ChurnDonutChart({ pieData, height = 300 }) {
  if (!pieData) return null
  return (
    <PlotlyChart
      height={height}
      data={[
        {
          type: 'pie',
          labels: pieData.labels,
          values: pieData.values,
          hole: 0.58,
          marker: { colors: [COLORS.retained, COLORS.churned] },
          textinfo: 'label+percent',
          hovertemplate: '<b>%{label}</b><br>Customers: %{value:,}<br>Share: %{percent}<extra></extra>',
        },
      ]}
      layout={{
        margin: { t: 16, r: 16, b: 16, l: 16 },
        showlegend: true,
        legend: { orientation: 'h', y: -0.08, x: 0.5, xanchor: 'center' },
      }}
    />
  )
}

export function CategoricalChurnBarChart({ section, height = 320, showChurnRateLine = true }) {
  if (!section || !section.categories?.length) return null

  const traces = [
    {
      type: 'bar',
      name: 'Retained (No)',
      x: section.categories,
      y: section.retained_counts,
      marker: { color: COLORS.retained, opacity: 0.85 },
      hovertemplate: '<b>%{x}</b><br>Retained: %{y:,}<extra></extra>',
    },
    {
      type: 'bar',
      name: 'Churned (Yes)',
      x: section.categories,
      y: section.churned_counts,
      marker: { color: COLORS.churned, opacity: 0.9 },
      hovertemplate: '<b>%{x}</b><br>Churned: %{y:,}<extra></extra>',
    },
  ]

  if (showChurnRateLine) {
    traces.push({
      type: 'scatter',
      mode: 'lines+markers',
      name: 'Churn Rate (%)',
      x: section.categories,
      y: section.churn_rates_pct,
      yaxis: 'y2',
      line: { color: COLORS.indigo, width: 2.5 },
      marker: { size: 7, color: COLORS.indigo },
      hovertemplate: '<b>%{x}</b><br>Churn Rate: %{y:.2f}%<extra></extra>',
    })
  }

  return (
    <PlotlyChart
      height={height}
      data={traces}
      layout={{
        barmode: 'group',
        margin: { t: 20, r: showChurnRateLine ? 52 : 20, b: 64, l: 50 },
        legend: { orientation: 'h', y: 1.12, x: 0 },
        yaxis: { title: 'Customers' },
        ...(showChurnRateLine
          ? {
              yaxis2: {
                title: 'Churn Rate (%)',
                overlaying: 'y',
                side: 'right',
                rangemode: 'tozero',
                showgrid: false,
              },
            }
          : {}),
      }}
    />
  )
}

export function HistogramChurnChart({ histogram, height = 300 }) {
  if (!histogram || !histogram.bin_labels?.length) return null
  return (
    <PlotlyChart
      height={height}
      data={[
        {
          type: 'bar',
          name: 'Retained (No)',
          x: histogram.bin_labels,
          y: histogram.retained_counts,
          marker: { color: COLORS.retained, opacity: 0.72 },
        },
        {
          type: 'bar',
          name: 'Churned (Yes)',
          x: histogram.bin_labels,
          y: histogram.churned_counts,
          marker: { color: COLORS.churned, opacity: 0.8 },
        },
      ]}
      layout={{
        barmode: 'overlay',
        margin: { t: 18, r: 20, b: 64, l: 48 },
        legend: { orientation: 'h', y: 1.12, x: 0 },
        xaxis: { tickangle: -25 },
        yaxis: { title: 'Customers' },
      }}
    />
  )
}

export function BoxPlotChurnChart({ boxPlots, yTitle = 'Value', height = 300 }) {
  if (!boxPlots || !boxPlots.length) return null
  const palette = [COLORS.indigo, COLORS.retained, COLORS.churned]

  return (
    <PlotlyChart
      height={height}
      data={boxPlots.map((box, idx) => ({
        type: 'box',
        name: box.group,
        q1: [box.q1],
        median: [box.median],
        q3: [box.q3],
        lowerfence: [box.lowerfence],
        upperfence: [box.upperfence],
        mean: [box.mean],
        marker: { color: palette[idx % palette.length] },
        boxmean: true,
      }))}
      layout={{
        margin: { t: 20, r: 20, b: 40, l: 55 },
        showlegend: false,
        yaxis: { title: yTitle },
      }}
    />
  )
}

export function HeatmapPlotlyChart({ heatmap, colorscale = 'RdBu', reversescale = true, zmin, zmax, height = 360 }) {
  const { theme } = useTheme()
  if (!heatmap || !heatmap.z_matrix?.length) return null

  return (
    <PlotlyChart
      height={height}
      data={[
        {
          type: 'heatmap',
          x: heatmap.x_labels,
          y: heatmap.y_labels,
          z: heatmap.z_matrix,
          text: heatmap.text_matrix,
          texttemplate: '%{text}',
          textfont: { size: 11, color: theme === 'dark' ? '#f8fafc' : '#0f172a' },
          colorscale,
          reversescale,
          zmin,
          zmax,
          colorbar: { title: heatmap.value_label },
          hovertemplate: '%{y} × %{x}<br><b>%{text}</b><extra></extra>',
        },
      ]}
      layout={{
        margin: { t: 20, r: 20, b: 70, l: 115 },
        xaxis: { tickangle: -20 },
      }}
    />
  )
}

export function ConfusionMatrixChart({ cm, height = 300 }) {
  if (!cm || !cm.matrix) return null
  const text = cm.matrix.map((row) => row.map((v) => `${v}`))
  return (
    <PlotlyChart
      height={height}
      data={[
        {
          type: 'heatmap',
          x: cm.labels.map((l) => `Pred: ${l}`),
          y: cm.labels.map((l) => `Actual: ${l}`),
          z: cm.matrix,
          text,
          texttemplate: '<b>%{text}</b>',
          textfont: { size: 15 },
          colorscale: 'Blues',
          showscale: false,
        },
      ]}
      layout={{
        margin: { t: 20, r: 20, b: 56, l: 120 },
        yaxis: { autorange: 'reversed' },
      }}
    />
  )
}

export function CurveComparisonChart({ models, curveKey = 'roc_curve', xTitle, yTitle, diagonal = false, height = 320 }) {
  if (!models || !models.length) return null
  const palette = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b']

  const traces = models.map((m, idx) => {
    const curve = m[curveKey]
    return {
      type: 'scatter',
      mode: 'lines',
      name: `${m.display_name}`,
      x: curve?.x || [],
      y: curve?.y || [],
      line: { width: 2.5, color: palette[idx % palette.length] },
    }
  })

  if (diagonal) {
    traces.push({
      type: 'scatter',
      mode: 'lines',
      name: 'Random Baseline',
      x: [0, 1],
      y: [0, 1],
      line: { dash: 'dash', width: 1.5, color: '#94a3b8' },
    })
  }

  return (
    <PlotlyChart
      height={height}
      data={traces}
      layout={{
        margin: { t: 20, r: 20, b: 48, l: 52 },
        legend: { orientation: 'h', y: 1.14, x: 0 },
        xaxis: { title: xTitle, range: [0, 1] },
        yaxis: { title: yTitle, range: [0, 1.02] },
      }}
    />
  )
}

export function FeatureImportanceChart({ items, height = 360 }) {
  if (!items || !items.length) return null
  const top = [...items].slice(0, 12).reverse()
  const colors = top.map((item) =>
    item.direction === 'increases_churn'
      ? COLORS.churned
      : item.direction === 'decreases_churn'
      ? COLORS.retained
      : COLORS.sky
  )

  return (
    <PlotlyChart
      height={height}
      data={[
        {
          type: 'bar',
          orientation: 'h',
          x: top.map((i) => Number((i.importance * 100).toFixed(2))),
          y: top.map((i) => i.feature),
          marker: { color: colors },
          hovertemplate: '<b>%{y}</b><br>Relative Importance: %{x:.2f}%<extra></extra>',
        },
      ]}
      layout={{
        margin: { t: 16, r: 24, b: 44, l: 190 },
        xaxis: { title: 'Relative Importance (%)' },
      }}
    />
  )
}

export function ProbabilityGaugeChart({ probabilityPct, height = 250 }) {
  const value = Number(probabilityPct || 0)
  const barColor = value >= 65 ? '#e11d48' : value >= 35 ? '#d97706' : '#059669'

  return (
    <PlotlyChart
      height={height}
      data={[
        {
          type: 'indicator',
          mode: 'gauge+number',
          value,
          number: { suffix: '%', font: { size: 32 } },
          gauge: {
            axis: { range: [0, 100], ticksuffix: '%' },
            bar: { color: barColor },
            steps: [
              { range: [0, 35], color: 'rgba(16, 185, 129, 0.16)' },
              { range: [35, 65], color: 'rgba(245, 158, 11, 0.18)' },
              { range: [65, 100], color: 'rgba(244, 63, 94, 0.18)' },
            ],
            threshold: {
              line: { color: '#4f46e5', width: 3 },
              thickness: 0.75,
              value: 50,
            },
          },
        },
      ]}
      layout={{
        margin: { t: 24, r: 28, b: 16, l: 28 },
      }}
    />
  )
}
