import type { ErrorIssue, IssueStatus } from './types'

export const issueStatuses = [
  { label: 'Open', value: 'open' as const },
  { label: 'Resolved', value: 'resolved' as const },
  { label: 'Ignored', value: 'ignored' as const }
]

export const levelColor = (level: ErrorIssue['level']) =>
  level === 'fatal' || level === 'error' ? 'error' as const : level === 'warning' ? 'warning' as const : 'neutral' as const

export const setIssueStatus = (id: string, status: IssueStatus) => api(`/errors/${id}/status`, { method: 'PUT', body: { status } })
