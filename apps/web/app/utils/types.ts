export type Role = 'admin' | 'member'

export interface User {
  id: string
  email: string
  role: Role
  created_at: string
}

export interface ApiToken {
  id: string
  name: string
  read_only: boolean
  expires_at: string | null
  last_used_at: string | null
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
  previews_enabled: boolean
  preview_of: string | null
  preview_repository: string | null
  preview_number: number | null
  expires_at: string | null
}

export interface Project {
  id: string
  name: string
  description: string
  created_at: string
  environments: Environment[]
  can_edit: boolean
}

export type AccessLevel = 'viewer' | 'editor'

export interface ProjectMember {
  user_id: string
  email: string
  level: AccessLevel
}

export interface EnvironmentRef {
  id: string
  name: string
  project: { id: string, name: string }
}

export interface AppConfig {
  source: 'image' | 'github' | 'git'
  image: string | null
  installation_id: number | null
  repository: string | null
  git_url: string | null
  branch: string | null
  auto_deploy: boolean
  watch_paths: string[]
  build_strategy: 'dockerfile' | 'static' | 'auto'
  build_context: string
  dockerfile_path: string
  build_command: string | null
  static_output: string
  metrics_port: number | null
  metrics_path: string
  start_command: string | null
  port: number | null
  health_path: string | null
  health_timeout: number
  memory_mb: number
  cpus: number
  volumes: { name: string, path: string }[]
  strategy: 'rolling' | 'recreate'
}

export interface AppJob {
  name: string
  command: string
  schedule: string | null
  timeout_minutes: number
}

export interface JobRun {
  id: string
  name: string
  command: string
  created_by: string | null
  status: string
  in_progress: boolean
  exit_code: number | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface JobStatus extends AppJob {
  next_run: string | null
  last_run: JobRun | null
}

// Not a part of AppConfig, so saving the other settings leaves the jobs alone.
export interface Application extends AppSummary, AppConfig {
  jobs: AppJob[]
  created_at: string
  environment: EnvironmentRef
}

export interface Variable {
  name: string
  value: string | null
  is_secret: boolean
  is_build: boolean
}

export interface Deployment {
  id: string
  status: string
  trigger: string
  created_by: string
  image: string | null
  ref: string | null
  commit_sha: string | null
  commit_message: string | null
  error: string | null
  rollback_of: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  application: { id: string, name: string, environment: EnvironmentRef }
}

export type ResourceKind = 'postgres' | 'redis' | 'rabbitmq' | 'mysql' | 'mongodb'

export interface Resource {
  id: string
  name: string
  kind: ResourceKind
  status: string
  error: string | null
  usage: { bytes?: number, connections?: number, service_bytes?: number, messages?: number }
  created_at: string
  environment: EnvironmentRef
  links: { variable: string, application: { id: string, name: string } }[]
}

export interface ResourceLink {
  id: string
  resource_id: string
  resource_name: string
  kind: ResourceKind
  status: string
  variables: string[]
}

export interface ServicesStatus {
  services: Record<ResourceKind, { installed: boolean, healthy: boolean, error: string | null }>
}

export interface GitHubStatus {
  connected: boolean
  name: string | null
  html_url: string | null
  install_url: string | null
  installations: { id: number, account: string, suspended: boolean }[]
  events: { delivery_id: string, event: string, repository: string | null, result: string, created_at: string }[]
}

export interface GitHubRepository {
  installation_id: number
  full_name: string
  private: boolean
  default_branch: string
}

export type RepositoryRef = Pick<AppConfig, 'repository' | 'installation_id' | 'branch'>

/** What the autodeploy.yaml of a repository describes. */
export interface Blueprint {
  services: Record<string, ResourceKind>
  applications: { name: string, image: string | null, port: number | null, services: string[], domains: string[] }[]
  dashboards: string[]
  alerts: string[]
  secrets: string[]
  unmentioned: string[]
}

export interface GitHubCommit {
  sha: string
  message: string
  author: string
  date: string
}

export interface Domain {
  id: string
  hostname: string
  https: boolean
  verified: boolean
  message: string | null
}

export interface ObservabilityStatus {
  enabled: boolean
}

export interface LogLine {
  at: string
  service: string | null
  level: string | null
  text: string
  trace_id: string | null
}

export interface MetricRow {
  at: number
  cpu: number | null
  memory: number | null
  requests: number | null
  errors: number | null
  p95: number | null
}

export interface Trace {
  id: string
  name: string
  service: string
  started_at: string
  duration_ms: number
}

export interface Span {
  id: string
  parent_id: string | null
  name: string
  service: string
  offset_ms: number
  duration_ms: number
  error: boolean
}

export interface PlatformEvent {
  id: string
  created_at: string
  level: 'info' | 'warning' | 'error'
  title: string
  message: string
  link: string | null
  key: string | null
  resolved_at: string | null
}

export interface AuditEntry {
  id: string
  created_at: string
  email: string
  ip: string
  method: string
  path: string
  status: number
}

export interface BackupItem {
  path: string
  label: string
  size: number
}

export interface Backup {
  name: string
  created_at: string
  items: BackupItem[]
}

export interface RemoteBackups {
  endpoint: string
  bucket: string
  folder: string
  region: string
  access_key: string
  keep: number
}

export interface BackupStatus {
  settings: { hour: number | null, keep: number }
  backups: Backup[]
  remote: RemoteBackups | null
  remote_backups: Backup[]
  running: boolean
}

export type PanelKind = 'line' | 'stat' | 'table' | 'logs' | 'text'
export type DataSource = 'prometheus' | 'loki'
export type Unit = 'number' | 'percent' | 'ratio' | 'bytes' | 'bytes_per_second' | 'seconds' | 'state'

export interface PanelQuery {
  expression: string
  label: string
  unit: Unit
  warn_at: number | null
  critical_at: number | null
}

export interface Panel {
  title: string
  kind: PanelKind
  description: string
  source: DataSource
  width: 3 | 4 | 6 | 8 | 12
  height: 120 | 240 | 400
  queries: PanelQuery[]
  text: string
}

export interface DashboardVariable {
  name: string
  title: string
  kind: 'label' | 'text'
  source: DataSource
  field: string
  selector: string
}

export interface DashboardContent {
  variables: DashboardVariable[]
  panels: Panel[]
}

export interface DashboardSummary {
  id: string
  name: string
  description: string
  built_in: boolean
}

export interface Dashboard extends DashboardSummary {
  content: DashboardContent
}

export interface PanelData {
  series: { label: string, query: number, points: [number, number | null][] }[]
  rows: { labels: Record<string, string>, values: (number | null)[] }[]
  lines: LogLine[]
  truncated: boolean
}

export type IssueStatus = 'open' | 'resolved' | 'ignored'

export interface ErrorIssue {
  id: string
  application_id: string
  application: string
  place: string
  title: string
  culprit: string
  level: 'fatal' | 'error' | 'warning' | 'info' | 'debug'
  status: IssueStatus
  count: number
  first_seen: string
  last_seen: string
  release: string | null
}

export interface ErrorFrame {
  file: string
  module: string
  function: string
  line: number | null
  in_app: boolean
  before: string[]
  code: string
  after: string[]
  vars: Record<string, unknown>
}

export interface ErrorEvent {
  at: string
  content: {
    message: string
    platform: string
    release: string
    environment: string
    server_name: string
    transaction: string
    trace_id: string | null
    sdk: string
    tags: Record<string, string>
    user: Record<string, unknown>
    request: { method: string, url: string, headers: Record<string, string>, data: unknown }
    exceptions: { type: string, value: string, handled: boolean, frames: ErrorFrame[] }[]
    breadcrumbs: { category: string, level: string, message: string }[]
    extra: Record<string, unknown>
  }
}

export interface ErrorIssueDetails {
  issue: ErrorIssue
  events: ErrorEvent[]
}

export type RuleStatus = 'off' | 'unknown' | 'ok' | 'pending' | 'firing' | 'failed'

export interface RuleContent {
  expression: string
  threshold: number
  source: DataSource
  above: boolean
  minutes: number
  severity: 'warning' | 'critical'
  unit: Unit
  description: string
}

export interface AlertRule {
  id: string
  name: string
  enabled: boolean
  content: RuleContent
  status: RuleStatus
  error: string
  breaches: { label: string, value: number, since: string, firing: boolean }[]
}

export type DashboardInput = Pick<Dashboard, 'name' | 'description' | 'content'>
export type AlertRuleInput = Pick<AlertRule, 'name' | 'enabled' | 'content'>

export interface MonitoringImport {
  dashboards: DashboardInput[]
  rules: AlertRuleInput[]
  notes: string[]
  yaml: string
}

export interface AlertChannel {
  id: string
  name: string
  kind: 'webhook' | 'telegram'
  chat_id: string
  min_level: PlatformEvent['level']
}

export interface AlertPolicy {
  paused_until: string | null
  remind_hours: number
  send_resolved: boolean
  new_errors: boolean
  disk_percent: number
}

export interface AlertSettings extends AlertPolicy {
  channels: AlertChannel[]
}

export interface CatalogEntry {
  id: string
  title: string
  description: string
  category: string
  icon: string
  website: string
  images: string[]
  memory_mb: number
  services: ResourceKind[]
}

export interface InstalledApplication {
  project_id: string
  login: string
  secrets: Record<string, string>
}
