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

export interface AppSummary {
  id: string
  name: string
  runtime_status: string
  stopped: boolean
  deleting: boolean
  port: number | null
}

export interface Environment {
  id: string
  name: string
  applications: AppSummary[]
}

export interface Project {
  id: string
  name: string
  description: string
  created_at: string
  environments: Environment[]
}

export interface EnvironmentRef {
  id: string
  name: string
  project: { id: string, name: string }
}

export interface AppConfig {
  image: string | null
  start_command: string | null
  port: number | null
  health_path: string | null
  health_timeout: number
  memory_mb: number
  cpus: number
  volumes: { name: string, path: string }[]
  strategy: 'rolling' | 'recreate'
}

export interface Application extends AppSummary, AppConfig {
  created_at: string
  environment: EnvironmentRef
}

export interface Variable {
  name: string
  value: string | null
  is_secret: boolean
}

export interface Deployment {
  id: string
  status: string
  trigger: string
  created_by: string
  image: string | null
  error: string | null
  rollback_of: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  application: { id: string, name: string, environment: EnvironmentRef }
}
