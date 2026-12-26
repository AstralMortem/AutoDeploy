<script setup lang="ts">
import type { TableColumn } from '@nuxt/ui'
import type { Panel, PanelData } from '~/utils/types'

type Row = PanelData['rows'][number]
const props = defineProps<{ panel: Panel, rows: Row[] }>()
const UButton = resolveComponent('UButton')

const sorting = ref<{ id: string, desc: boolean }[]>([])
const sortable = (title: string): TableColumn<Row>['header'] => ({ column }) => {
  const sorted = column.getIsSorted()
  return h(UButton, {
    color: 'neutral',
    variant: 'ghost',
    size: 'sm',
    class: '-mx-2.5',
    label: title,
    trailingIcon: sorted ? (sorted === 'desc' ? 'i-lucide-arrow-down' : 'i-lucide-arrow-up') : undefined,
    onClick: () => column.toggleSorting()
  })
}

const columns = computed<TableColumn<Row>[]>(() => {
  const labels = [...new Set(props.rows.flatMap(row => Object.keys(row.labels)))]
  return [
    ...labels.map(label => ({ id: `label-${label}`, accessorFn: (row: Row) => row.labels[label], header: sortable(label) })),
    ...props.panel.queries.map((query, index): TableColumn<Row> => ({
      id: `value-${index}`,
      accessorFn: row => row.values[index] ?? undefined,
      header: sortable(query.label || `Value ${index + 1}`),
      sortUndefined: 'last',
      cell: ({ getValue }) => {
        const value = getValue<number | undefined>()
        return value === undefined ? '' : h('span', { class: ['tabular-nums', valueColor(value, query)] }, formatUnit(value, query.unit))
      }
    }))
  ]
})
</script>

<template>
  <UTable
    v-model:sorting="sorting"
    :data="rows"
    :columns="columns"
    sticky
    :style="{ maxHeight: `${Math.max(panel.height, 240)}px` }"
  />
</template>
