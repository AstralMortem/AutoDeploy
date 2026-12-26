<script setup lang="ts">
import type { PlatformEvent } from '~/utils/types'

const { data: events, refresh } = await useApi<PlatformEvent[]>('/events')
usePolling(refresh, 15_000)
const columns = [
  { accessorKey: 'created_at', header: 'When' },
  { accessorKey: 'title', header: 'Event' },
  { id: 'state', header: 'State' }
]
const state = (event: PlatformEvent) => event.key
  ? event.resolved_at ? { label: 'Resolved', color: 'success' as const } : { label: 'Open', color: event.level === 'error' ? 'error' as const : 'warning' as const }
  : event.level === 'error' ? { label: 'Error', color: 'error' as const } : event.level === 'warning' ? { label: 'Warning', color: 'warning' as const } : { label: 'Info', color: 'neutral' as const }
</script>

<template>
  <UTable
    :data="events ?? []"
    :columns="columns"
    empty="Nothing has happened yet"
  >
    <template #created_at-cell="{ row }">
      <span :title="formatTime(row.original.created_at)">{{ formatAgo(row.original.created_at) }}</span>
    </template>
    <template #title-cell="{ row }">
      <ULink
        v-if="row.original.link"
        :to="row.original.link"
        class="font-medium text-highlighted"
      >
        {{ row.original.title }}
      </ULink>
      <span
        v-else
        class="font-medium text-highlighted"
      >{{ row.original.title }}</span>
      <p class="whitespace-normal text-sm text-muted">
        {{ row.original.message }}
      </p>
    </template>
    <template #state-cell="{ row }">
      <UBadge
        variant="subtle"
        v-bind="state(row.original)"
      />
    </template>
  </UTable>
</template>
