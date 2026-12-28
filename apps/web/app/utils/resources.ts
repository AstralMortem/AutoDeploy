import type { Resource, ResourceKind } from './types'

export const resourceKinds: Record<ResourceKind, { label: string, icon: string, description: string, schemes: string[] }> = {
  postgres: { label: 'PostgreSQL', icon: 'i-lucide-database', description: 'Own database and role', schemes: ['postgresql', 'postgresql+asyncpg', 'postgresql+psycopg', 'postgres'] },
  redis: { label: 'Redis', icon: 'i-lucide-zap', description: 'Own user, limited to keys with its prefix', schemes: ['redis'] },
  rabbitmq: { label: 'RabbitMQ', icon: 'i-lucide-list-ordered', description: 'Own virtual host and user', schemes: ['amqp'] },
  mysql: { label: 'MySQL', icon: 'i-lucide-database', description: 'Own database and user', schemes: ['mysql', 'mysql+pymysql', 'mysql+aiomysql', 'mysql+asyncmy', 'mysql2'] },
  mongodb: { label: 'MongoDB', icon: 'i-lucide-leaf', description: 'Own database and user', schemes: ['mongodb'] }
}

export function resourceUsage({ usage }: Resource): string {
  if (usage.bytes !== undefined) return `${formatBytes(usage.bytes)}, ${formatCount(usage.connections ?? 0, 'connection')}`
  if (usage.messages !== undefined) return formatCount(usage.messages, 'message')
  if (usage.service_bytes !== undefined) return `${formatBytes(usage.service_bytes)} in the whole service`
  return ''
}
