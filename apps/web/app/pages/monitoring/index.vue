<script setup lang="ts">
import type { ObservabilityStatus } from '~/utils/types'

const isAdmin = useIsAdmin()
const { data: status } = await useApi<ObservabilityStatus>('/observability', { key: 'observability' })
</script>

<template>
  <AppPage title="Monitoring">
    <template #actions>
      <template v-if="isAdmin && status?.enabled">
        <ImportMonitoring />
        <DashboardForm />
      </template>
    </template>
    <TelemetryGate>
      <DashboardGrid />
    </TelemetryGate>
  </AppPage>
</template>
