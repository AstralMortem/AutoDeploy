<script setup lang="ts">
import type { Span } from '~/utils/types'

const props = defineProps<{ spans: Span[] }>()

const total = computed(() => Math.max(...props.spans.map(span => span.offset_ms + span.duration_ms), 0.001))
const depths = computed(() => {
  const parents = new Map(props.spans.map(span => [span.id, span.parent_id]))
  const depth = (id: string, level = 0): number => {
    const parent = parents.get(id)
    return parent && parents.has(parent) && level < 20 ? depth(parent, level + 1) : level
  }
  return new Map(props.spans.map(span => [span.id, depth(span.id)]))
})
</script>

<template>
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
