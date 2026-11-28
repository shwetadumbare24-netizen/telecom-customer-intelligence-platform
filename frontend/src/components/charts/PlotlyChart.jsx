import { useEffect, useRef } from 'react'
import Plotly from 'plotly.js-dist-min'
import { useTheme } from '../../context/ThemeContext'

export default function PlotlyChart({ data, layout = {}, config = {}, height = 320 }) {
  const containerRef = useRef(null)
  const { theme } = useTheme()

  useEffect(() => {
    const el = containerRef.current
    if (!el || !data) return

    const isDark = theme === 'dark'
    const textColor = isDark ? '#cbd5e1' : '#334155'
    const gridColor = isDark ? 'rgba(148, 163, 184, 0.14)' : 'rgba(148, 163, 184, 0.25)'

    const mergedLayout = {
      autosize: true,
      height,
      margin: { t: 28, r: 24, b: 48, l: 54, ...(layout.margin || {}) },
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: {
        family: 'Inter, system-ui, sans-serif',
        size: 12,
        color: textColor,
        ...(layout.font || {}),
      },
      hoverlabel: {
        bgcolor: isDark ? '#1e293b' : '#0f172a',
        bordercolor: isDark ? '#475569' : '#0f172a',
        font: { color: '#f8fafc', size: 12 },
      },
      ...layout,
      xaxis: {
        gridcolor: gridColor,
        zerolinecolor: gridColor,
        automargin: true,
        ...(layout.xaxis || {}),
      },
      yaxis: {
        gridcolor: gridColor,
        zerolinecolor: gridColor,
        automargin: true,
        ...(layout.yaxis || {}),
      },
    }

    const mergedConfig = {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ['lasso2d', 'select2d'],
      ...config,
    }

    Plotly.react(el, data, mergedLayout, mergedConfig)

    const observer = new ResizeObserver(() => {
      if (
        el &&
        el.isConnected &&
        el.offsetParent !== null &&
        el.clientWidth > 0 &&
        el.clientHeight > 0
      ) {
        Promise.resolve(Plotly.Plots.resize(el)).catch(() => {})
      }
    })
    observer.observe(el)

    return () => {
      observer.disconnect()
    }
  }, [data, layout, config, height, theme])

  useEffect(() => {
    const el = containerRef.current
    return () => {
      if (el) Plotly.purge(el)
    }
  }, [])

  return <div ref={containerRef} className="w-full" style={{ minHeight: `${height}px` }} />
}
