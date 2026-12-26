export type Role = 'admin' | 'member'

export interface User {
  id: string
  email: string
  role: Role
  created_at: string
}

export interface PlatformSettings {
  platform_name: string
  platform_domain: string | null
  apps_domain: string | null
  server_ip: string | null
}

export interface ServerStatus {
  updated_at: string
  cpu_count: number
  load_1m: number
  memory_total: number
  memory_used: number
  disk_total: number
  disk_used: number
  uptime_seconds: number
  kernel: string
}
