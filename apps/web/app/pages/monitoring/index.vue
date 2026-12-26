<script setup lang="ts">
import type { ObservabilityStatus } from '~/utils/types'

const isAdmin = useIsAdmin()
const { data: status } = await useApi<ObservabilityStatus>('/observability', { key: 'observability' })
</script>

<template>
  <AppPage title="Monitoring">
    <template #actions>
      <UButton
        v-if="status?.grafana_url"
        :to="status.grafana_url"
        target="_blank"
        color="neutral"
        variant="soft"
        trailing-icon="i-lucide-external-link"
        label="Grafana"
      />
      <DashboardForm v-if="isAdmin && status?.enabled" />
    </template>
    <TelemetryGate>
      <DashboardGrid />
    </TelemetryGate>
  </AppPage>
</template>
