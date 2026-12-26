<script setup lang="ts">
const props = defineProps<{ values: Record<string, unknown> }>()
const entries = computed(() => Object.entries(props.values)
  .filter(([, value]) => value !== null && value !== undefined && value !== '')
  .map(([name, value]) => ({ name, text: typeof value === 'string' ? value : JSON.stringify(value) })))
</script>

<template>
  <dl
    v-if="entries.length"
    class="grid gap-x-4 gap-y-1 text-xs sm:grid-cols-[minmax(6rem,12rem)_1fr]"
  >
    <template
      v-for="entry in entries"
      :key="entry.name"
    >
      <dt class="truncate text-muted">
        {{ entry.name }}
      </dt>
      <dd class="break-all font-mono">
        {{ entry.text }}
      </dd>
    </template>
  </dl>
</template>
