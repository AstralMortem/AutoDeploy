import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { ZodType } from 'zod'
import { defaultAppConfig } from '../app/utils/appConfig.ts'
import * as s from '../app/utils/schemas.ts'

/** The fields with an error, as the form names them. An empty field fails twice; the form shows the first message. */
const errors = (schema: ZodType, state: unknown) => [...new Set(schema.safeParse(state).error?.issues.map(issue => issue.path.join('.')))]
const app = (changes: object) => ({ ...defaultAppConfig(), name: 'shop', ...changes })
const appErrors = (changes: object) => errors(s.newAppSchema(app(changes)), app(changes))

test('an application is checked for the fields that its source shows', () => {
  assert.deepEqual(appErrors({ source: 'image', image: 'ghcr.io/owner/app:1.2' }), [])
  assert.deepEqual(appErrors({ source: 'image', build_context: '/no' }), ['image'])
  assert.deepEqual(appErrors({}), ['repository', 'branch'])
  assert.deepEqual(appErrors({ source: 'git', git_url: 'https://user:pw@host/x.git', branch: '-x' }), ['git_url', 'branch'])
  assert.deepEqual(appErrors({ source: 'git', git_url: 'https://gitlab.com/a/b.git', branch: 'main', build_strategy: 'static', static_output: '', dockerfile_path: '' }), ['static_output'])
  assert.deepEqual(appErrors({ source: 'git', git_url: 'https://gitlab.com/a/b.git', branch: 'main', build_strategy: 'auto', static_output: '', dockerfile_path: '' }), [])
})

test('settings of an application', () => {
  const image = { source: 'image', image: 'nginx' }
  assert.deepEqual(appErrors({ ...image, port: null, health_path: '', start_command: '' }), [])
  assert.deepEqual(appErrors({ ...image, name: 'postgres', port: 70000, health_path: 'health', cpus: 0 }), ['port', 'health_path', 'cpus', 'name'])
  assert.deepEqual(appErrors({ ...image, metrics_path: 'x' }), [])
  assert.deepEqual(appErrors({ ...image, metrics_path: 'x', metrics_port: 9000 }), ['metrics_path'])
  assert.deepEqual(appErrors({ ...image, volumes: [{ name: 'data', path: '/a' }, { name: 'other', path: 'b' }] }), ['volumes.1.path'])
  assert.deepEqual(appErrors({ ...image, volumes: [{ name: 'data', path: '/a' }, { name: 'data', path: '/a' }] }), ['volumes.1.name', 'volumes.1.path'])
})

test('names, hostnames and addresses', () => {
  const name = (value: string) => errors(s.environmentSchema, { name: value }).length
  assert.deepEqual(['a', 'a-1', 'a'.repeat(40)].map(name), [0, 0, 0])
  assert.ok(['', 'A', '1a', 'a-', 'a'.repeat(41)].every(name))
  const host = (hostname: string) => errors(s.domainSchema, { hostname }).length
  assert.deepEqual(['app.example.com', ' App.Example.com. '].map(host), [0, 0])
  assert.ok(['', 'localhost', 'https://a.example.com', 'a..com'].every(host))
  const settings = { platform_name: 'x', platform_domain: null, apps_domain: '', server_ip: '2001:db8::1' }
  assert.deepEqual(errors(s.platformSchema, settings), [])
  assert.equal(s.platformSchema.safeParse({ ...settings, server_ip: '1.2.3' }).error?.issues[0]?.message, 'An address such as 203.0.113.10')
  const copy = (url: string) => errors(s.copySchema('postgres', ''), { url }).length
  assert.deepEqual(['postgresql://u:p@host:5432/db', 'postgresql+asyncpg://u:p@host/db'].map(copy), [0, 0])
  assert.ok(['mysql://u:p@host/db', 'postgresql://host', 'host/db'].every(copy))
})

test('a saved secret may stay empty, a new one may not', () => {
  const channel = { name: 'x', webhook_url: '', bot_token: '', chat_id: '1' }
  assert.deepEqual(errors(s.channelSchema('webhook', true), channel), [])
  assert.deepEqual(errors(s.channelSchema('webhook', false), channel), ['webhook_url'])
  assert.ok(errors(s.channelSchema('telegram', false), channel).every(name => name === 'bot_token'))
  assert.deepEqual(errors(s.channelSchema('webhook', true), { ...channel, webhook_url: 'ftp://x.example.com' }), ['webhook_url'])
})

test('lists name the row that is wrong', () => {
  const row = (name: string) => ({ name, value: null })
  assert.deepEqual(errors(s.variablesSchema, [row('A'), row('1B'), row('A')]), ['1.name', '2.name'])
  const variable = { name: 'env', title: 'Env', kind: 'label', field: 'env', selector: '' }
  assert.deepEqual(errors(s.dashboardVariablesSchema, [variable, { ...variable, name: 'job', field: '' }]).at(0), '1.field')
  assert.deepEqual(errors(s.dashboardVariablesSchema, [{ ...variable, kind: 'text', field: '' }]), [])
  assert.deepEqual(errors(s.projectSchema, { name: 'x', description: '', secrets: { KEY: '' } }), ['secrets.KEY'])
})

test('schedules', () => {
  const job = (schedule: string) => errors(s.jobSchema, { name: 'x', command: 'x', schedule, timeout_minutes: 60 }).length
  assert.deepEqual(['', '0 3 * * *', '@daily'].map(job), [0, 0, 0])
  assert.equal(job('0 3 * *'), 1)
})
