<script setup lang="ts">
import type { Deployment } from '~/utils/types'

const props = defineProps<{ appId?: string, limit?: number, readonly?: boolean }>()
const query = { application_id: props.appId, limit: props.limit ?? 30 }
const { data: deployments, refresh } = await useApi<Deployment[]>('/deployments', { query })
usePolling(refresh, 4_000)

const { run } = useAction()
const more = ref(true)

async function rollback(deployment: Deployment) {
  await run(async () => {
    const created = await api<Deployment>(`/deployments/${deployment.id}/rollback`, { method: 'POST' })
    await navigateTo(`/deployments/${created.id}`)
  })
}

async function loadOlder() {
  const older = await api<Deployment[]>('/deployments', { query: { ...query, before: older_than() } })
  extra.value.push(...older)
  more.value = older.length === query.limit
}
const extra = ref<Deployment[]>([])
const older_than = () => (extra.value.at(-1) ?? deployments.value?.at(-1))?.id
const rows = computed(() => {
  const seen = new Set(deployments.value?.map(item => item.id))
  return [...deployments.value ?? [], ...extra.value.filter(item => !seen.has(item.id))]
})

const columns = [
  { id: 'status', header: 'Status' },
  ...(props.appId ? [] : [{ id: 'application', header: 'Application' }]),
  { id: 'source', header: 'Source' },
  { id: 'started', header: 'Created' },
  { id: 'duration', header: 'Duration' },
  { id: 'actions' }
]
const duration = (row: Deployment) => row.started_at && row.finished_at
  ? formatDuration((new Date(row.finished_at).getTime() - new Date(row.started_at).getTime()) / 1000)
  : ''
</script>

<template>
  <div class="space-y-3">
    <UTable
      :data="rows"
      :columns="columns"
      empty="No deployments yet"
    >
      <template #status-cell="{ row }">
        <ULink
          :to="`/deployments/${row.original.id}`"
          :aria-label="`Deployment ${statusLook(row.original.status).label}`"
        >
          <StatusBadge :status="row.original.status" />
        </ULink>
      </template>
      <template #application-cell="{ row }">
        <ULink
          :to="`/applications/${row.original.application.id}`"
          class="font-medium text-highlighted"
        >
          {{ row.original.application.name }}
        </ULink>
        <p class="text-xs text-muted">
          {{ row.original.application.environment.project.name }} / {{ row.original.application.environment.name }}
        </p>
      </template>
      <template #source-cell="{ row }">
        <DeploymentSource :deployment="row.original" />
      </template>
      <template #started-cell="{ row }">
        <span :title="formatTime(row.original.created_at)">{{ formatAgo(row.original.created_at) }}</span>
        <p class="text-xs text-muted">
          {{ row.original.trigger }} by {{ row.original.created_by }}
        </p>
      </template>
      <template #duration-cell="{ row }">
        {{ duration(row.original) }}
      </template>
      <template #actions-cell="{ row }">
        <UButton
          v-if="appId && !readonly && ['superseded', 'rolled_back'].includes(row.original.status) && row.original.image"
          size="sm"
          color="neutral"
          variant="soft"
          icon="i-lucide-undo-2"
          label="Roll back to this"
          @click="rollback(row.original)"
        />
      </template>
    </UTable>
    <UButton
      v-if="!limit && more && rows.length >= query.limit"
      color="neutral"
      variant="ghost"
      label="Load older"
      block
      @click="loadOlder"
    />
  </div>
</template>
