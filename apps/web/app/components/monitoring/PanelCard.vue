<script setup lang="ts">
import type { Panel } from '~/utils/types'

const props = defineProps<{
  panel: Panel
  hours: number
  values: Record<string, string[]>
  dashboardId?: string
  index?: number
}>()
const ready = computed(() => props.panel.queries.length > 0 && props.panel.queries.every(query => query.expression.trim()))
</script>

<template>
  <UCard
    :ui="{ root: 'h-full', header: 'flex items-start justify-between gap-2' }"
  >
    <template #header>
      <div class="min-w-0">
        <h2 class="truncate font-semibold text-highlighted">
          {{ panel.title || 'Untitled' }}
        </h2>
        <p
          v-if="panel.description"
          class="text-sm text-muted"
        >
          {{ panel.description }}
        </p>
      </div>
      <slot name="actions" />
    </template>
    <p
      v-if="panel.kind === 'text'"
      class="whitespace-pre-line text-sm"
    >
      {{ panel.text }}
    </p>
    <PanelResult
      v-else-if="ready"
      v-bind="props"
    />
    <p
      v-else
      class="text-sm text-muted"
    >
      Enter a query to see the data.
    </p>
  </UCard>
</template>
