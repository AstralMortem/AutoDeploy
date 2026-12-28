import type { AlertRule, PlatformEvent, RuleContent, RuleStatus } from './types'

export const severities = [
  { label: 'Warning', value: 'warning' as const },
  { label: 'Critical', value: 'critical' as const }
]
export const channelKinds = [
  { label: 'Webhook: Slack, Discord, Mattermost, Google Chat', value: 'webhook' as const },
  { label: 'Telegram', value: 'telegram' as const }
]
export const channelLevels: { label: string, value: PlatformEvent['level'] }[] = [
  { label: 'Everything', value: 'info' },
  { label: 'Warnings and critical alerts', value: 'warning' },
  { label: 'Critical alerts only', value: 'error' }
]

export const ruleLooks: Record<RuleStatus, { label: string, color: 'neutral' | 'success' | 'warning' | 'error' }> = {
  off: { label: 'Off', color: 'neutral' },
  unknown: { label: 'Not checked yet', color: 'neutral' },
  ok: { label: 'OK', color: 'success' },
  pending: { label: 'Pending', color: 'warning' },
  firing: { label: 'Firing', color: 'error' },
  failed: { label: 'Query fails', color: 'error' }
}

export const newRuleContent = (): RuleContent => ({
  expression: '', threshold: 0, source: 'prometheus', above: true, minutes: 5, severity: 'warning', unit: 'number', description: ''
})

export function describeRule({ content }: Pick<AlertRule, 'content'>): string {
  const duration = content.minutes ? ` for ${content.minutes} min` : ''
  if (content.unit === 'state') return `${content.above ? 'Up' : 'Down'}${duration}`
  return `${content.above ? 'Above' : 'Below'} ${formatUnit(content.threshold, content.unit)}${duration}`
}
