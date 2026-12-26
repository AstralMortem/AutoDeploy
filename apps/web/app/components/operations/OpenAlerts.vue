<script setup lang="ts">
import type { PlatformEvent } from '~/utils/types'

defineProps<{ showEmpty?: boolean }>()
const { data: alerts, refresh } = await useApi<PlatformEvent[]>('/events', { query: { open_only: true } })
usePolling(refresh, 30_000)
</script>

<template>
  <UAlert
    v-for="alert in alerts"
    :key="alert.id"
    :color="alert.level === 'error' ? 'error' : 'warning'"
    variant="subtle"
    icon="i-lucide-triangle-alert"
    :title="alert.title"
    :description="alert.message"
    :actions="alert.link ? [{ label: 'Open', to: alert.link, color: 'neutral', variant: 'subtle' }] : []"
  />
  <UEmpty
    v-if="showEmpty && !alerts?.length"
    icon="i-lucide-circle-check"
    title="No open alerts"
    description="Problems appear here, on the overview and in your channels."
  />
</template>
