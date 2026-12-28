<script setup lang="ts">
import type { ErrorIssue, IssueStatus } from '~/utils/types'

const props = defineProps<{ appId?: string, environmentId?: string }>()
const status = ref<IssueStatus>('open')
const { data: issues, refresh, error } = await useApi<ErrorIssue[]>('/errors', {
  query: computed(() => ({ status: status.value, application_id: props.appId, environment_id: props.environmentId }))
})
usePolling(refresh, 15_000)

const columns = computed(() => [
  { accessorKey: 'title', header: 'Error' },
  ...(props.appId ? [] : [{ accessorKey: 'application', header: 'Application' }]),
  { accessorKey: 'count', header: 'Times' },
  { accessorKey: 'last_seen', header: 'Last seen' },
  { accessorKey: 'first_seen', header: 'First seen' }
])
const empty = computed(() => status.value === 'open' ? 'No open errors' : `No ${status.value} errors`)
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center gap-2">
      <UTabs
        v-model="status"
        :items="issueStatuses"
        :content="false"
        color="neutral"
        size="sm"
        aria-label="Status"
      />
      <slot name="filters" />
    </div>
    <UAlert
      v-if="error"
      color="error"
      variant="subtle"
      :title="errorMessage(error)"
    />
    <UTable
      v-else
      :data="issues ?? []"
      :columns="columns"
      :empty="empty"
    >
      <template #title-cell="{ row }">
        <div class="flex max-w-xl items-start gap-2">
          <UBadge
            :color="levelColor(row.original.level)"
            variant="subtle"
            size="sm"
            class="capitalize"
            :label="row.original.level"
          />
          <div class="min-w-0">
            <ULink
              :to="`/errors/${row.original.id}`"
              class="block truncate font-medium text-highlighted"
            >
              {{ row.original.title }}
            </ULink>
            <p class="truncate font-mono text-xs text-muted">
              {{ row.original.culprit }}
            </p>
          </div>
        </div>
      </template>
      <template #application-cell="{ row }">
        <ULink
          :to="`/applications/${row.original.application_id}`"
          class="text-highlighted"
        >
          {{ row.original.application }}
        </ULink>
        <p class="text-xs text-muted">
          {{ row.original.place }}
        </p>
      </template>
      <template #count-cell="{ row }">
        <span class="tabular-nums">{{ row.original.count.toLocaleString('en') }}</span>
      </template>
      <template #last_seen-cell="{ row }">
        <span :title="formatTime(row.original.last_seen)">{{ formatAgo(row.original.last_seen) }}</span>
      </template>
      <template #first_seen-cell="{ row }">
        <span :title="formatTime(row.original.first_seen)">{{ formatAgo(row.original.first_seen) }}</span>
      </template>
    </UTable>
  </div>
</template>
