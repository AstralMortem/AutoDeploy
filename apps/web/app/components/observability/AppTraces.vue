<script setup lang="ts">
defineProps<{ appId: string }>()
</script>

<template>
  <TelemetryGate>
    <TraceTable :app-id="appId" />
  </TelemetryGate>
</template>
