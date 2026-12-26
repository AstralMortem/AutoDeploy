import type { DashboardVariable, Panel, PanelQuery, Unit } from './types'

export const panelKinds = [
  { label: 'Line chart', value: 'line' as const, icon: 'i-lucide-chart-line' },
  { label: 'Current values', value: 'stat' as const, icon: 'i-lucide-gauge' },
  { label: 'Table', value: 'table' as const, icon: 'i-lucide-table' },
  { label: 'Log lines', value: 'logs' as const, icon: 'i-lucide-scroll-text' },
  { label: 'Text', value: 'text' as const, icon: 'i-lucide-text' }
]
export const dataSources = [
  { label: 'Metrics (Prometheus)', value: 'prometheus' as const },
  { label: 'Logs (Loki)', value: 'loki' as const }
]
export const panelWidths = [
  { label: 'Quarter', value: 3 as const },
  { label: 'Third', value: 4 as const },
  { label: 'Half', value: 6 as const },
  { label: 'Two thirds', value: 8 as const },
  { label: 'Full', value: 12 as const }
]
export const panelHeights = [
  { label: 'Low', value: 120 as const },
  { label: 'Medium', value: 240 as const },
  { label: 'High', value: 400 as const }
]
export const units: { label: string, value: Unit }[] = [
  { label: 'Number', value: 'number' },
  { label: 'Percent, 0 to 100', value: 'percent' },
  { label: 'Ratio, 0 to 1', value: 'ratio' },
  { label: 'Bytes', value: 'bytes' },
  { label: 'Bytes per second', value: 'bytes_per_second' },
  { label: 'Seconds', value: 'seconds' },
  { label: 'Up or down', value: 'state' }
]

export const newQuery = (): PanelQuery => ({ expression: '', label: '', unit: 'number', warn_at: null, critical_at: null })
export const newPanel = (): Panel => ({
  title: '', kind: 'line', description: '', source: 'prometheus', width: 6, height: 240, queries: [newQuery()], text: ''
})
export const newVariable = (): DashboardVariable => ({ name: '', title: '', kind: 'label', source: 'prometheus', field: '', selector: '' })

const large = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 2 })
const small = new Intl.NumberFormat('en', { maximumSignificantDigits: 2 })
const formatNumber = (value: number) => (Math.abs(value) < 1 ? small : large).format(value)

export function formatUnit(value: number, unit: Unit): string {
  if (value < 0) return `-${formatUnit(-value, unit)}`
  switch (unit) {
    case 'percent': return `${formatNumber(value)}%`
    case 'ratio': return `${formatNumber(value * 100)}%`
    case 'bytes': return formatBytes(value)
    case 'bytes_per_second': return `${formatBytes(value)}/s`
    case 'seconds': return value >= 60 ? formatDuration(value) : value >= 1 ? `${formatNumber(value)} s` : `${formatNumber(value * 1000)} ms`
    case 'state': return value >= 1 ? 'Up' : 'Down'
    default: return formatNumber(value)
  }
}

/** Colour of a value; without limits only "down" stands out. */
export function valueColor(value: number, { unit, warn_at: warn, critical_at: critical }: PanelQuery): string {
  if (unit === 'state') return value >= 1 ? 'text-success' : 'text-error'
  const lowIsBad = warn !== null && critical !== null && critical < warn
  const reached = (limit: number | null) => limit !== null && (lowIsBad ? value <= limit : value >= limit)
  return reached(critical) ? 'text-error' : reached(warn) ? 'text-warning' : 'text-highlighted'
}
