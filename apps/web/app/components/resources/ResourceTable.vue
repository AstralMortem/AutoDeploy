<script setup lang="ts">
import type { Resource } from '~/utils/types'

const props = defineProps<{ environmentId?: string, readonly?: boolean }>()
const { data: resources, refresh } = await useApi<Resource[]>('/resources', { query: props.environmentId ? { environment_id: props.environmentId } : {} })
usePolling(refresh, 5_000)

const columns = computed(() => [
  { accessorKey: 'name', header: 'Name' },
  ...(props.environmentId ? [] : [{ id: 'environment', header: 'Environment' }]),
  { accessorKey: 'status', header: 'Status' },
  { id: 'users', header: 'Used by' },
  { id: 'usage', header: 'Usage' },
  ...(props.readonly ? [] : [{ id: 'actions' }])
])

async function rotate(resource: Resource) {
  await api(`/resources/${resource.id}/rotate`, { method: 'POST' })
  await refresh()
}
async function remove(resource: Resource) {
  await api(`/resources/${resource.id}`, { method: 'DELETE' })
  await refresh()
}
</script>

<template>
  <UTable
    :data="resources"
    :columns="columns"
    empty="No databases, caches or queues yet"
  >
    <template #name-cell="{ row }">
      <div class="flex items-center gap-2">
        <UIcon
          :name="resourceKinds[row.original.kind].icon"
          class="size-4"
        />
        <span class="font-medium text-highlighted">{{ row.original.name }}</span>
        <span class="text-xs text-muted">{{ resourceKinds[row.original.kind].label }}</span>
      </div>
    </template>
    <template #environment-cell="{ row }">
      {{ row.original.environment.project.name }} / {{ row.original.environment.name }}
    </template>
    <template #status-cell="{ row }">
      <StatusBadge :status="row.original.status" />
      <p
        v-if="row.original.error"
        class="mt-1 max-w-xs whitespace-normal text-xs text-error"
      >
        {{ row.original.error }}
      </p>
    </template>
    <template #users-cell="{ row }">
      <ULink
        v-for="link in row.original.links"
        :key="link.application.id + link.variable"
        :to="`/applications/${link.application.id}`"
        class="me-2"
      >
        {{ link.application.name }}
      </ULink>
    </template>
    <template #usage-cell="{ row }">
      {{ resourceUsage(row.original) }}
    </template>
    <template #actions-cell="{ row }">
      <div class="flex justify-end gap-1">
        <RevealButton
          v-if="row.original.status === 'ready'"
          :resource-id="row.original.id"
        />
        <CopyDatabase
          v-if="row.original.status === 'ready' && ['postgres', 'mysql', 'mongodb'].includes(row.original.kind)"
          :resource="row.original"
        />
        <ConfirmButton
          title="Rotate password"
          description="The old password stops working and every application using this service is redeployed."
          icon="i-lucide-refresh-cw"
          confirm-label="Rotate"
          :action="() => rotate(row.original)"
        />
        <ConfirmButton
          title="Delete service"
          description="All its data is deleted. This cannot be undone."
          :phrase="row.original.name"
          :action="() => remove(row.original)"
        />
      </div>
    </template>
  </UTable>
</template>
