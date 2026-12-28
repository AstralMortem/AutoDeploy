<script setup lang="ts">
const isAdmin = useIsAdmin()
const tabs = computed(() => [
  { label: 'Open', icon: 'i-lucide-siren', slot: 'open' as const },
  { label: 'Rules', icon: 'i-lucide-list-checks', slot: 'rules' as const },
  ...(isAdmin.value ? [{ label: 'Configuration', icon: 'i-lucide-sliders-horizontal', slot: 'configuration' as const }] : [])
])
const tab = useTab(tabs)
</script>

<template>
  <AppPage title="Alerts">
    <UTabs
      v-model="tab"
      :items="tabs"
      value-key="slot"
      variant="link"
    >
      <template #open>
        <div class="space-y-4">
          <OpenAlerts show-empty />
        </div>
      </template>
      <template #rules>
        <TelemetryGate>
          <RuleTable />
        </TelemetryGate>
      </template>
      <template #configuration>
        <AlertConfiguration />
      </template>
    </UTabs>
  </AppPage>
</template>
