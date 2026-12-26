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
        <TraceSpans :spans="spans" />
      </template>
    </USlideover>
  </div>
</template>
