<script setup lang="ts">
import type { ServerStatus } from '~/utils/types'

const { data: server, refresh } = await useApi<ServerStatus | null>('/infrastructure/server')
usePolling(refresh, 15_000)

const stale = computed(() => server.value && Date.now() - new Date(server.value.updated_at).getTime() > 60_000)
const cards = computed(() => {
  const s = server.value
  if (!s) return []
  return [
    { label: 'CPU load', icon: 'i-lucide-cpu', percent: s.load_1m / s.cpu_count * 100, detail: `${s.load_1m.toFixed(2)} on ${s.cpu_count} cores` },
    { label: 'Memory', icon: 'i-lucide-memory-stick', percent: s.memory_used / s.memory_total * 100, detail: `${formatBytes(s.memory_used)} of ${formatBytes(s.memory_total)}` },
    { label: 'Disk', icon: 'i-lucide-hard-drive', percent: s.disk_used / s.disk_total * 100, detail: `${formatBytes(s.disk_used)} of ${formatBytes(s.disk_total)}` }
  ]
})
const color = (percent: number) => percent > 90 ? 'error' : percent > 75 ? 'warning' : 'primary'
</script>

<template>
  <div class="space-y-4">
    <UAlert
      v-if="!server || stale"
      color="warning"
      variant="subtle"
      icon="i-lucide-triangle-alert"
      title="The worker is not reporting"
      description="Deployments and provisioning wait until it is back. Check: docker logs ad-worker"
    />
    <div
      v-if="server"
      class="grid gap-4 md:grid-cols-3"
    >
      <UCard
        v-for="card in cards"
        :key="card.label"
      >
        <div class="flex items-center gap-2 text-sm text-muted">
          <UIcon :name="card.icon" />
          {{ card.label }}
          <span class="ms-auto font-medium text-highlighted">{{ Math.round(card.percent) }}%</span>
        </div>
        <UProgress
          class="my-3"
          :model-value="Math.min(card.percent, 100)"
          :color="color(card.percent)"
          :aria-label="card.label"
        />
        <p class="text-xs text-muted">
          {{ card.detail }}
        </p>
      </UCard>
    </div>
    <p
      v-if="server"
      class="text-xs text-dimmed"
    >
      Up {{ formatDuration(server.uptime_seconds) }}, kernel {{ server.kernel }}
    </p>
  </div>
</template>
