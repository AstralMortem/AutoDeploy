<script setup lang="ts">
import type { Panel, PanelData } from '~/utils/types'

const props = defineProps<{ panel: Panel, series: PanelData['series'] }>()

const items = computed(() => props.series.map(({ label, query: index, points }) => {
  const query = props.panel.queries[index] ?? newQuery()
  const value = points.at(-1)?.[1] ?? null
  return { label, text: value === null ? '–' : formatUnit(value, query.unit), color: value === null ? 'text-muted' : valueColor(value, query) }
}))
</script>

<template>
  <dl
    class="flex flex-wrap items-center justify-around gap-4 overflow-auto"
    :style="{ height: `${panel.height}px` }"
  >
    <div
      v-for="(item, index) in items"
      :key="index"
      class="text-center"
    >
      <dt class="text-sm text-muted">
        {{ item.label }}
      </dt>
      <dd
        class="text-2xl font-semibold"
        :class="item.color"
      >
        {{ item.text }}
      </dd>
    </div>
  </dl>
</template>
