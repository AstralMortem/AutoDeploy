<script setup lang="ts">
import type { Application, Deployment, Project } from '~/utils/types'

const id = useRoute().params.id as string
const { data: app, refresh, error } = await useApi<Application>(`/applications/${id}`)
if (error.value) throw createError({ statusCode: 404, message: 'Application not found', fatal: true })
usePolling(refresh, 5_000)
const { data: project } = await useApi<Project>(`/projects/${app.value!.environment.project.id}`)

const { pending, run } = useAction()
const deploy = (ref?: string) => run(async () => {
  const created = await api<Deployment>(`/applications/${id}/deployments`, { method: 'POST', body: { ref } })
  await navigateTo(`/deployments/${created.id}`)
})
const control = (action: string) => run(() => api(`/applications/${id}/actions/${action}`, { method: 'POST' }), `${action} requested`)

const controls = computed(() => [
  { label: 'Restart', icon: 'i-lucide-rotate-cw', onSelect: () => control('restart') },
  app.value!.stopped
    ? { label: 'Start', icon: 'i-lucide-play', onSelect: () => control('start') }
    : { label: 'Stop', icon: 'i-lucide-square', onSelect: () => control('stop') }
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
</script>

<template>
  <AppPage :title="app!.name">
    <template #leading>
      <UButton
        color="neutral"
        variant="ghost"
        size="sm"
        icon="i-lucide-arrow-left"
        :label="`${app!.environment.project.name} / ${app!.environment.name}`"
        :to="`/projects/${app!.environment.project.id}?environment=${app!.environment.id}`"
      />
    </template>
    <template #trailing>
      <StatusBadge :status="app!.runtime_status" />
    </template>
    <template
      v-if="project?.can_edit"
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
      :items="tabs"
      variant="link"
      :ui="{ list: 'overflow-x-auto overflow-y-hidden', trigger: 'shrink-0', content: 'pt-4' }"
    >
      <template #deployments>
        <DeploymentTable :app-id="id" />
      </template>
      <template #domains>
        <DomainManager :app="app!" />
      </template>
      <template #variables>
        <VariableEditor :app-id="id" />
      </template>
      <template #services>
        <AppLinks :app="app!" />
      </template>
      <template #jobs>
        <JobManager :app="app!" />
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
          @saved="refresh()"
        />
      </template>
    </UTabs>
  </AppPage>
</template>
