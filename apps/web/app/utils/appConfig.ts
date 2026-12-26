import type { AppConfig } from './types'

export const defaultAppConfig = (): AppConfig => ({
  source: 'github',
  image: null,
  installation_id: null,
  repository: null,
  git_url: null,
  branch: null,
  auto_deploy: true,
  watch_paths: [],
  build_strategy: 'dockerfile',
  build_context: '.',
  dockerfile_path: 'Dockerfile',
  build_command: null,
  static_output: 'dist',
  metrics_port: null,
  metrics_path: '/metrics',
  start_command: null,
  port: 8000,
  health_path: null,
  health_timeout: 60,
  memory_mb: 512,
  cpus: 1,
  volumes: [],
  strategy: 'rolling'
})

/** Only the configurable fields, with empty inputs as null. */
export function toAppConfig(source: AppConfig): AppConfig {
  const keys = Object.keys(defaultAppConfig()) as (keyof AppConfig)[]
  return Object.fromEntries(keys.map(key => [key, source[key] === '' || source[key] === undefined ? null : source[key]])) as unknown as AppConfig
}
