<script setup lang="ts">
import type { AuditEntry } from '~/utils/types'

const { data: entries } = await useApi<AuditEntry[]>('/audit')
const columns = [
  { accessorKey: 'created_at', header: 'When' },
  { accessorKey: 'email', header: 'Who' },
  { accessorKey: 'ip', header: 'From' },
  { accessorKey: 'status', header: 'Result' },
  { id: 'request', header: 'Request' }
]
</script>

<template>
  <UTable
    :data="entries ?? []"
    :columns="columns"
    empty="No changes yet"
  >
    <template #created_at-cell="{ row }">
      {{ formatTime(row.original.created_at) }}
    </template>
    <template #request-cell="{ row }">
      <code class="text-xs">{{ row.original.method }} {{ row.original.path.replace('/api/v1', '') }}</code>
    </template>
    <template #status-cell="{ row }">
      <UBadge
        variant="subtle"
        :color="row.original.status < 400 ? 'success' : 'warning'"
        :label="String(row.original.status)"
      />
    </template>
  </UTable>
</template>
