export function formatBytes(value: number): string {
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const step = value >= 1 ? Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1) : 0
  return `${(value / 1024 ** step).toFixed(step > 1 ? 1 : 0)} ${units[step]}`
}

export const formatCount = (count: number, noun: string) => `${count} ${noun}${count === 1 ? '' : 's'}`

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ${Math.floor(seconds % 3600 / 60)}m`
  return `${Math.floor(seconds / 86400)}d ${Math.floor(seconds % 86400 / 3600)}h`
}

const relative = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })

export function formatAgo(date: string): string {
  const seconds = (new Date(date).getTime() - Date.now()) / 1000
  const [unit, size] = ([['day', 86400], ['hour', 3600], ['minute', 60]] as const)
    .find(([, size]) => Math.abs(seconds) >= size) ?? ['second', 1]
  return relative.format(Math.round(seconds / size), unit)
}

export function formatTime(date: string): string {
  return new Date(date).toLocaleString()
}

export function formatMoment(date: string): string {
  return new Date(date).toLocaleString([], { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
