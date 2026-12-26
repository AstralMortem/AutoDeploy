<script setup lang="ts">
import type { ErrorEvent, LogLine, ObservabilityStatus, Span } from '~/utils/types'

const props = defineProps<{ appId: string, event: ErrorEvent }>()
const { data: status } = useNuxtData<ObservabilityStatus>('observability')

// Most SDKs number their traces themselves. Only those that follow OpenTelemetry are found here.
const { data: spans } = useApi<Span[]>(() => `/traces/${props.event.content.trace_id}`, {
  lazy: true, immediate: !!status.value?.enabled && !!props.event.content.trace_id, watch: false
})
const { data: logs, error } = useApi<LogLine[]>(`/applications/${props.appId}/telemetry/logs`, {
  lazy: true, immediate: !!status.value?.enabled, query: { around: props.event.at }, watch: false
})
const lines = computed(() => (logs.value ?? []).map(line => ({ prefix: new Date(line.at).toLocaleTimeString(), text: line.text })))
</script>

<template>
  <div
    v-if="status?.enabled"
    class="space-y-4"
  >
    <UCard
      v-if="spans?.length"
      title="Trace"
    >
      <TraceSpans :spans="spans" />
    </UCard>
    <UCard
      title="Logs"
      description="One minute before and after"
    >
      <p
        v-if="error"
        class="text-sm text-muted"
      >
        {{ errorMessage(error) }}
      </p>
      <LogView
        v-else
        :lines="lines"
        :height="240"
        empty="No lines at that moment"
      />
    </UCard>
  </div>
</template>
