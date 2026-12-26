<script setup lang="ts">
defineProps<{ appId: string }>()
</script>

<template>
  <TelemetryGate>
    <MetricCharts :app-id="appId" />
  </TelemetryGate>
</template>
