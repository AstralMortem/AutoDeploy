<script setup lang="ts">
import type { Span, Trace } from '~/utils/types'

const props = defineProps<{ appId: string }>()
const query = reactive({ hours: 1, errors: false, min_ms: 0 })
const { data: traces, refresh, error } = await useApi<Trace[]>(`/applications/${props.appId}/telemetry/traces`, { query })
usePolling(refresh, 15_000)

const slow = [{ label: 'Any duration', value: 0 }, { label: 'Over 100 ms', value: 100 }, { label: 'Over 1 s', value: 1000 }]
const columns = [
  { accessorKey: 'name', header: 'Request' },
  { accessorKey: 'duration_ms', header: 'Duration' },
  { accessorKey: 'started_at', header: 'Started' }
]

const selected = ref<Trace>()
const spans = ref<Span[]>([])
const { run } = useAction()
const open = (trace: Trace) => run(async () => {
  spans.value = await api<Span[]>(`/traces/${trace.id}`)
  selected.value = trace
})
const isOpen = computed({
  get: () => !!selected.value,
  set: () => (selected.value = undefined)
})

const total = computed(() => Math.max(...spans.value.map(span => span.offset_ms + span.duration_ms), 0.001))
const depths = computed(() => {
  const parents = new Map(spans.value.map(span => [span.id, span.parent_id]))
  const depth = (id: string, level = 0): number => {
    const parent = parents.get(id)
    return parent && parents.has(parent) && level < 20 ? depth(parent, level + 1) : level
  }
  return new Map(spans.value.map(span => [span.id, depth(span.id)]))
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-end gap-3">
      <USwitch
        v-model="query.errors"
        label="Failed only"
      />
      <USelect
        v-model="query.min_ms"
        :items="slow"
        aria-label="Minimum duration"
        class="w-36"
      />
      <USelect
        v-model="query.hours"
        :items="ranges"
        aria-label="Time range"
        class="w-40"
      />
    </div>
    <UAlert
      v-if="error"
      color="error"
      variant="subtle"
      :title="errorMessage(error)"
    />
    <UTable
      v-else
      :data="traces ?? []"
      :columns="columns"
      empty="No traces. The application needs an OpenTelemetry SDK; its settings are already in the environment."
    >
      <template #name-cell="{ row }">
        <UButton
          variant="link"
          class="px-0 font-mono"
          :label="row.original.name"
          @click="open(row.original)"
        />
      </template>
      <template #duration_ms-cell="{ row }">
        {{ row.original.duration_ms }} ms
      </template>
      <template #started_at-cell="{ row }">
        {{ formatAgo(row.original.started_at) }}
      </template>
    </UTable>

    <USlideover
      v-model:open="isOpen"
      :title="selected?.name"
      :description="selected?.id"
      :ui="{ content: 'sm:max-w-3xl' }"
    >
      <template #body>
        <ol class="space-y-2 text-sm">
          <li
            v-for="span in spans"
            :key="span.id"
          >
            <div
              class="flex justify-between gap-3"
              :style="{ paddingInlineStart: `${depths.get(span.id)! * 12}px` }"
            >
              <span class="truncate">
                {{ span.name }}
                <span class="text-xs text-muted">{{ span.service }}</span>
                <UBadge
                  v-if="span.error"
                  color="error"
                  variant="subtle"
                  size="sm"
                  label="Failed"
                />
              </span>
              <span class="shrink-0 tabular-nums text-muted">{{ span.duration_ms.toFixed(1) }} ms</span>
            </div>
            <div class="mt-1 h-1.5 rounded bg-elevated">
              <div
                class="h-full min-w-0.5 rounded"
                :class="span.error ? 'bg-error' : 'bg-primary'"
                :style="{ marginInlineStart: `${span.offset_ms / total * 100}%`, width: `${span.duration_ms / total * 100}%` }"
              />
            </div>
          </li>
        </ol>
      </template>
    </USlideover>
  </div>
</template>
