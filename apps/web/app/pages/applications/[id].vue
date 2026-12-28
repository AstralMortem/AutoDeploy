<script setup lang="ts">
import type { Application, Deployment } from '~/utils/types'

const id = useRoute().params.id as string
const { data: app, refresh, error } = await useApi<Application>(`/applications/${id}`)
if (error.value) throw createError({ statusCode: 404, message: 'Application not found', fatal: true })
usePolling(refresh, 5_000)
const canEdit = await useCanEdit(app.value!.environment.project.id)

const { pending, run } = useAction()
const deploy = (ref?: string) => run(async () => {
  const created = await api<Deployment>(`/applications/${id}/deployments`, { method: 'POST', body: { ref } })
  await navigateTo(`/deployments/${created.id}`)
})
const control = (action: string, message: string) => run(() => api(`/applications/${id}/actions/${action}`, { method: 'POST' }), message)

const controls = computed(() => [
  { label: 'Restart', icon: 'i-lucide-rotate-cw', onSelect: () => control('restart', 'Restart requested') },
  app.value!.stopped
    ? { label: 'Start', icon: 'i-lucide-play', onSelect: () => control('start', 'Start requested') }
    : { label: 'Stop', icon: 'i-lucide-square', onSelect: () => control('stop', 'Stop requested') }
])

const tabs = [
  { label: 'Deployments', slot: 'deployments' as const },
  { label: 'Domains', slot: 'domains' as const },
  { label: 'Variables', slot: 'variables' as const },
  { label: 'Services', slot: 'services' as const },
  { label: 'Jobs', slot: 'jobs' as const },
  { label: 'Logs', slot: 'logs' as const },
  { label: 'Errors', slot: 'errors' as const },
  { label: 'Metrics', slot: 'metrics' as const },
  { label: 'Traces', slot: 'traces' as const },
  { label: 'Settings', slot: 'settings' as const }
]
const tab = useTab(tabs)
</script>

<template>
  <AppPage
    :title="app!.name"
    :back="{
      label: `${app!.environment.project.name} / ${app!.environment.name}`,
      to: `/projects/${app!.environment.project.id}?environment=${app!.environment.id}`
    }"
  >
    <template #trailing>
      <StatusBadge :status="app!.runtime_status" />
    </template>
    <template
      v-if="canEdit"
      #actions
    >
      <UDropdownMenu
        v-if="app!.runtime_status !== 'none'"
        :items="controls"
      >
        <UButton
          color="neutral"
          variant="soft"
          icon="i-lucide-power"
          aria-label="Start, stop or restart"
        />
      </UDropdownMenu>
      <UFieldGroup>
        <UButton
          icon="i-lucide-rocket"
          label="Deploy"
          :loading="pending"
          @click="deploy()"
        />
        <DeployRefModal
          v-if="app!.source !== 'image'"
          :app="app!"
          :deploy="deploy"
        />
      </UFieldGroup>
    </template>
    <UTabs
      v-model="tab"
      :items="tabs"
      value-key="slot"
      variant="link"
    >
      <template #deployments>
        <DeploymentTable
          :app-id="id"
          :readonly="!canEdit"
        />
      </template>
      <template #domains>
        <DomainManager
          :app="app!"
          :readonly="!canEdit"
        />
      </template>
      <template #variables>
        <VariableEditor
          :app-id="id"
          :readonly="!canEdit"
        />
      </template>
      <template #services>
        <AppLinks
          :app="app!"
          :readonly="!canEdit"
        />
      </template>
      <template #jobs>
        <JobManager
          :app="app!"
          :readonly="!canEdit"
        />
      </template>
      <template #logs>
        <AppLogs :app-id="id" />
      </template>
      <template #errors>
        <AppErrors :app-id="id" />
      </template>
      <template #metrics>
        <AppMetrics :app-id="id" />
      </template>
      <template #traces>
        <AppTraces :app-id="id" />
      </template>
      <template #settings>
        <AppSettings
          :app="app!"
          :readonly="!canEdit"
          @saved="refresh()"
        />
      </template>
    </UTabs>
  </AppPage>
</template>
