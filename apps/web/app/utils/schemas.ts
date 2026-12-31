import * as z from 'zod'
import type { AlertChannel, AppConfig, Panel, ResourceKind } from './types'

// The same rules as presentation/schemas.py in the API, which has the last word. Here they answer before a request.
// Only fields that the form shows are checked: an error on a hidden one could not be corrected.

const text = (max: number) => z.string('Required').max(max, `At most ${max} characters`)
const required = (max: number) => text(max).min(1, 'Required')
const whole = (min: number, max: number) => z.number('Enter a number').int('Enter a whole number').min(min, `At least ${min}`).max(max, `At most ${max}`)
const optional = <T extends z.ZodType>(schema: T) => z.preprocess(value => value || null, schema.nullable())

const slug = required(40).regex(/^[a-z]([a-z0-9-]*[a-z0-9])?$/, 'Lowercase letters, digits and dashes. Starts with a letter')
const reserved = ['postgres', 'redis', 'rabbitmq', 'mysql', 'mongodb', 'alloy', 'traefik', 'localhost']
const appName = slug.refine(name => !reserved.includes(name), 'Reserved for a shared service')
const hostname = z.string().trim().toLowerCase()
  .regex(/^(?!.{255})([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]\.?$/, 'A hostname such as app.example.com')
const gitRef = required(250).regex(/^\w[\w./+@#-]*$/, 'A branch, a tag or a commit id')
const relativePath = required(200).regex(/^[\w.@-][\w./@-]*$/, 'A path without a slash in front or spaces')
const urlPath = text(200).regex(/^\/\S*$/, 'Starts with a slash')
const email = required(320).regex(/^[^\s@]+@[^\s@]+$/, 'An address such as you@example.com')
const newPassword = text(256).min(10, 'At least 10 characters')
const described = { name: required(64), description: text(500) }

/** Marks every item whose `key` another item before it has too. */
const unique = <T>(key: keyof T & string) => (items: T[], context: z.RefinementCtx) => items.forEach((item, index) => {
  if (item[key] && items.findIndex(other => other[key] === item[key]) < index) {
    context.addIssue({ code: 'custom', path: [index, key], message: 'Already in use above' })
  }
})

// Identity
export const loginSchema = z.object({ email, password: required(256) })
export const setupSchema = z.object({ token: required(256), platform_name: required(64), email, password: newPassword })
export const passwordSchema = z.object({ current: required(256), new: newPassword })
export const userSchema = z.object({ email, password: newPassword })
export const tokenSchema = z.object({ name: required(64) })

// Settings
export const platformSchema = z.object({
  platform_name: required(64),
  platform_domain: optional(hostname),
  apps_domain: optional(hostname),
  server_ip: optional(z.union([z.ipv4(), z.ipv6()], 'An address such as 203.0.113.10'))
})
export const cloudflareSchema = z.object({ token: text(200).min(10, 'At least 10 characters') })
export const backupSchema = z.object({ keep: whole(1, 365) })
/** `connected`: the server has the secret key, and an empty one keeps it. */
export const remoteBackupsSchema = (connected: boolean) => z.object({
  endpoint: required(300).regex(/^(https?:\/\/)?[^\s/@]+\/?$/, 'Only the address, such as https://s3.eu-central-1.amazonaws.com'),
  bucket: required(63).regex(/^[a-z0-9][a-z0-9.-]+[a-z0-9]$/, 'At least 3 small letters, digits, dots and dashes'),
  folder: required(200).regex(/^[\w-]+(\/[\w-]+)*$/, 'Letters, digits and dashes, such as servers/first'),
  region: required(40).regex(/^[a-z0-9-]+$/, 'Small letters, digits and dashes'),
  keep: whole(1, 3650),
  access_key: required(200),
  secret_key: connected ? text(500) : required(500)
})
export const organizationSchema = z.object({ organization: optional(z.string().regex(/^[\w-]+$/, 'The name in its GitHub address')) })

// Projects
const secrets = z.record(z.string(), required(65536))
export const projectSchema = z.object({ ...described, secrets })
export const blueprintSchema = z.object({ secrets })
export const environmentSchema = z.object({ name: slug })
export const memberSchema = z.object({ user: z.string('Choose a user') })
export const installSchema = z.object({ name: appName, place: z.string('Choose an environment') })
export const resourceSchema = z.object({ name: slug })

const sourceSchemes: Partial<Record<ResourceKind, string>> = {
  postgres: 'postgres|postgresql', mysql: 'mysql|mysql2|mariadb', mongodb: 'mongodb|mongodb\\+srv'
}
export const copySchema = (kind: ResourceKind, example: string) => z.object({
  url: z.string().trim().min(1, 'Required').max(2000, 'At most 2000 characters')
    .regex(new RegExp(`^(${sourceSchemes[kind]})(\\+\\w+)?://[^/]+/.+`), `An address such as ${example}`)
})

// Applications
const sourceFields = {
  image: { image: z.string('Required').trim().min(1, 'Required').max(300, 'At most 300 characters').regex(/^[a-z0-9][a-z0-9._/:-]*(:\w[\w.-]{0,127})?(@sha256:[0-9a-f]{64})?$/, 'An image such as ghcr.io/owner/app:1.2') },
  github: {
    repository: z.string('Choose a repository'),
    branch: gitRef,
    watch_paths: z.array(text(200).regex(/^[^/\s][^\n]*$/, 'Paths start without a slash')).max(50, 'At most 50 paths')
  },
  git: {
    git_url: required(300).regex(/^https:\/\/[\w.-]+(:\d+)?\/[\w./~-]+$/, 'An address such as https://gitlab.com/group/project.git, without a password'),
    branch: gitRef
  }
}
export const appConfigSchema = ({ source, build_strategy, metrics_port }: AppConfig) => z.object({
  ...sourceFields[source],
  ...(source !== 'image' && {
    build_context: relativePath,
    ...(build_strategy === 'static' && { static_output: relativePath, build_command: optional(text(2000)) }),
    ...(build_strategy === 'dockerfile' && { dockerfile_path: relativePath })
  }),
  ...(metrics_port && { metrics_path: urlPath }),
  start_command: optional(text(2000)),
  port: whole(1, 65535).nullish(),
  health_path: optional(urlPath),
  health_timeout: whole(5, 900),
  memory_mb: whole(16, 1_048_576),
  cpus: z.number('Enter a number').min(0.1, 'At least 0.1').max(256, 'At most 256'),
  metrics_port: whole(1, 65535).nullish(),
  volumes: z.array(z.object({
    name: slug,
    path: required(200).regex(/^\/[^:]+$/, 'Starts with a slash')
  })).max(20, 'At most 20 volumes').superRefine(unique('name')).superRefine(unique('path'))
})
export const newAppSchema = (config: AppConfig) => appConfigSchema(config).extend({ name: appName })
export const variablesSchema = z.array(z.object({
  name: required(128).regex(/^[A-Za-z_]\w*$/, 'Letters, digits and underscores'),
  value: text(65536).nullable()
})).superRefine(unique('name'))
export const domainSchema = z.object({ hostname })
export const deployRefSchema = z.object({ target: gitRef })
export const jobSchema = z.object({
  name: slug,
  command: required(2000),
  // The server checks each part, and names the wrong one.
  schedule: optional(text(100).regex(/^\s*(@\w+|\S+(\s+\S+){4})\s*$/, 'Five parts, as in 0 3 * * *')),
  timeout_minutes: whole(1, 1440)
})

// Alerts and monitoring
export const alertPolicySchema = z.object({ disk_percent: whole(50, 99) })
/** `keepsSecret`: the server has the URL or token, and an empty one keeps it. */
export const channelSchema = (kind: AlertChannel['kind'], keepsSecret: boolean) => {
  const secret = <T extends z.ZodType>(schema: T) => keepsSecret ? optional(schema) : schema
  return z.object({
    name: required(64),
    ...(kind === 'webhook'
      ? { webhook_url: secret(z.url({ protocol: /^https?$/, error: 'An address such as https://hooks.slack.com/services/...' })) }
      : { bot_token: secret(required(200).regex(/^\d+:[\w-]+$/, 'A token such as 123456:ABC-def')), chat_id: required(64) })
  })
}
export const ruleSchema = z.object({
  name: required(100),
  content: z.object({
    expression: required(4000),
    threshold: z.number('Enter a number'),
    minutes: whole(0, 1440),
    description: text(500)
  })
})
export const dashboardSchema = z.object(described)
export const panelSchema = (kind: Panel['kind']) => z.object({
  title: required(100),
  description: text(500),
  ...(kind === 'text'
    ? { text: text(10_000) }
    : { queries: z.array(z.object({ expression: required(4000), label: text(200) })) })
})
const variableBase = { name: required(31).regex(/^[a-z][a-z0-9_]*$/, 'Small letters, digits and underscores'), title: required(50) }
export const dashboardVariablesSchema = z.array(z.discriminatedUnion('kind', [
  z.object({ ...variableBase, kind: z.literal('text') }),
  z.object({
    ...variableBase,
    kind: z.literal('label'),
    field: required(100).regex(/^[A-Za-z_]\w*$/, 'Letters, digits and underscores'),
    selector: text(500)
  })
])).superRefine(unique('name'))
