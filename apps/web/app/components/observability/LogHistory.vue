<script setup lang="ts">
import { refDebounced } from '@vueuse/core'
import type { LogLine } from '~/utils/types'

const props = defineProps<{ appId: string }>()
const query = reactive({ hours: 1, search: '', level: 'all' })
const search = refDebounced(toRef(query, 'search'), 400)
const levels = ['all', 'debug', 'info', 'warning', 'error', 'critical']

const { data, error } = await useApi<LogLine[]>(`/applications/${props.appId}/telemetry/logs`, {
  query: computed(() => ({
    hours: query.hours, search: search.value, level: query.level === 'all' ? '' : query.level
  }))
})
const lines = computed(() => (data.value ?? []).map(line => ({
  prefix: new Date(line.at).toLocaleString([], { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }),
  text: line.text
})))
</script>

<template>
  <div class="space-y-3">
    <div class="flex flex-wrap gap-2">
      <UInput
        v-model="query.search"
        icon="i-lucide-search"
        placeholder="Search all lines"
        aria-label="Search all lines"
        class="min-w-48 flex-1"
      />
      <USelect
        v-model="query.level"
        :items="levels"
        aria-label="Level"
        class="w-32"
      />
      <USelect
        v-model="query.hours"
        :items="logRanges"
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
    <LogView
      v-else
      :lines="lines"
      empty="Nothing found. The newest 1000 matching lines are shown."
    />
  </div>
</template>
