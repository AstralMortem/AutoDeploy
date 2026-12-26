export const ranges = [
  { label: 'Last hour', value: 1 },
  { label: 'Last 6 hours', value: 6 },
  { label: 'Last 24 hours', value: 24 },
  { label: 'Last 3 days', value: 72 },
  { label: 'Last 7 days', value: 168 }
]
/** The observability stack keeps logs for three days. */
export const logRanges = ranges.slice(0, 4)
