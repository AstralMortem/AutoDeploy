import type { AppConfig } from './types'

export const defaultAppConfig = (): AppConfig => ({
  image: null,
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
