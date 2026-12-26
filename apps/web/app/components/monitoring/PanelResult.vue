<script setup lang="ts">
import type { Panel, PanelData } from '~/utils/types'

/** Loads and shows the data of one panel. With `dashboardId` it runs the saved query, without it the one given here. */
const props = defineProps<{
  panel: Panel
  hours: number
  values: Record<string, string[]>
  dashboardId?: string
  index?: number
}>()

const { data, error, refresh } = useApi<PanelData>(
  () => props.dashboardId ? `/dashboards/${props.dashboardId}/panels/${props.index}` : '/dashboards/preview/panel',
  {
    lazy: true,
    query: computed(() => ({
      hours: props.hours,
      values: JSON.stringify(props.values),
      panel: props.dashboardId ? undefined : JSON.stringify(props.panel)
    }))
  }
)
usePolling(refresh, 30_000)

const lines = computed(() => (data.value?.lines ?? []).map(line => ({
  prefix: formatMoment(line.at), text: line.service ? `${line.service}  ${line.text}` : line.text
})))
</script>

<template>
  <UAlert
    v-if="error"
    color="error"
    variant="subtle"
    :title="errorMessage(error)"
  />
  <USkeleton
    v-else-if="!data"
    :style="{ height: `${panel.height}px` }"
  />
  <LogView
    v-else-if="panel.kind === 'logs'"
    :lines="lines"
    :height="panel.height"
    empty="No lines in this period"
  />
  <p
    v-else-if="!data.series.length && !data.rows.length"
    class="flex items-center justify-center text-sm text-muted"
    :style="{ height: `${panel.height}px` }"
  >
    No data in this period
  </p>
  <PanelChart
    v-else-if="panel.kind === 'line'"
    :panel="panel"
    :series="data.series"
    :hours="hours"
  />
  <PanelStats
    v-else-if="panel.kind === 'stat'"
    :panel="panel"
    :series="data.series"
  />
  <PanelTable
    v-else
    :panel="panel"
    :rows="data.rows"
  />
  <p
    v-if="data?.truncated && !error"
    class="mt-2 text-xs text-muted"
  >
    Not everything is shown. {{ panel.kind === 'logs' ? 'These are the newest 1000 lines.' : 'Narrow the query or choose a variable.' }}
  </p>
</template>
