<script setup lang="ts">
import type { Panel, PanelData } from '~/utils/types'

const props = defineProps<{ panel: Panel, series: PanelData['series'], hours: number }>()

const categories = computed(() => props.series.map((item, index) => ({ key: `s${index}`, label: item.label })))
const rows = computed<Record<string, number | string | null>[]>(() => {
  const byTime = new Map<number, Record<string, number | string | null>>()
  props.series.forEach((item, index) => {
    for (const [at, value] of item.points) {
      if (!byTime.has(at)) byTime.set(at, {})
      byTime.get(at)![`s${index}`] = value
    }
  })
  return [...byTime].sort(([a], [b]) => a - b).map(([at, row]) => ({
    ...row,
    time: new Date(at).toLocaleString([], props.hours > 24
      ? { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }
      : { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  }))
})
// A line needs two neighbours: a single error would be invisible without its point.
const hasLonePoint = computed(() => categories.value.some(({ key }) => rows.value.some((row, index) =>
  typeof row[key] === 'number' && typeof rows.value[index - 1]?.[key] !== 'number' && typeof rows.value[index + 1]?.[key] !== 'number')))
const format = (value: number) => formatUnit(value, props.panel.queries[0]?.unit ?? 'number')
</script>

<template>
  <UChart
    type="line"
    :data="rows"
    index="time"
    :categories="categories"
    :format="format"
    :points="hasLonePoint"
    :height="panel.height"
    :transition="false"
    :aria-label="panel.title"
  />
</template>
