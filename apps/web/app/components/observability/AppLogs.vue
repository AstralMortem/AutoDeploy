<script setup lang="ts">
defineProps<{ appId: string }>()

const mode = ref('live')
const modes = [{ label: 'Live', value: 'live' }, { label: 'History', value: 'history' }]
</script>

<template>
  <div class="space-y-3">
    <UTabs
      v-model="mode"
      :items="modes"
      :content="false"
      color="neutral"
      size="sm"
      class="w-48"
    />
    <ContainerLogs
      v-if="mode === 'live'"
      :app-id="appId"
    />
    <TelemetryGate v-else>
      <LogHistory :app-id="appId" />
    </TelemetryGate>
  </div>
</template>
