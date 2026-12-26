<script setup lang="ts">
import type { MetricRow, ObservabilityStatus } from '~/utils/types'

const props = defineProps<{ appId: string }>()
const hours = ref(1)
const { data: status } = useNuxtData<ObservabilityStatus>('observability')
const { data, refresh, error } = await useApi<MetricRow[]>(`/applications/${props.appId}/telemetry/metrics`, { query: { hours } })
usePolling(refresh, 30_000)

const rows = computed(() => (data.value ?? []).map(row => ({
  ...row,
  time: new Date(row.at).toLocaleString([], hours.value > 24
    ? { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }
    : { hour: '2-digit', minute: '2-digit', second: '2-digit' })
})))
const charts = [
  { title: 'CPU, cores', format: (v: number) => v.toFixed(2), categories: [{ key: 'cpu' as const, label: 'CPU' }] },
  { title: 'Memory', format: formatBytes, categories: [{ key: 'memory' as const, label: 'Memory' }] },
  {
    title: 'Requests per second',
    format: (v: number) => v.toFixed(2),
    traced: true,
    categories: [{ key: 'requests' as const, label: 'All' }, { key: 'errors' as const, label: 'Failed', color: 'error' }]
  },
  { title: 'Response time, 95th percentile', format: (v: number) => `${Math.round(v)} ms`, traced: true, categories: [{ key: 'p95' as const, label: 'p95' }] }
]
const hasData = (chart: typeof charts[number]) => rows.value.some(row => row[chart.categories[0]!.key] !== null)
</script>

<template>
  <div class="space-y-4">
    <div class="flex justify-end gap-2">
      <UButton
        v-if="status?.grafana_url"
        :to="status.grafana_url"
        target="_blank"
        color="neutral"
        variant="soft"
        trailing-icon="i-lucide-external-link"
        label="Grafana"
      />
      <USelect
        v-model="hours"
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
    <div
      v-else
      class="grid gap-4 lg:grid-cols-2"
    >
      <UCard
        v-for="chart in charts"
        :key="chart.title"
        :title="chart.title"
      >
        <UChart
          v-if="hasData(chart)"
          type="line"
          :data="rows"
          index="time"
          :categories="chart.categories"
          :format="chart.format"
          :height="200"
          :transition="false"
          :aria-label="chart.title"
        />
        <p
          v-else
          class="flex h-50 items-center justify-center text-center text-sm text-muted"
        >
          {{ chart.traced ? 'No requests traced. Needs an OpenTelemetry SDK in the application.' : 'No data in this period' }}
        </p>
      </UCard>
    </div>
  </div>
</template>
