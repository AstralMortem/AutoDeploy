<script setup lang="ts">
const isAdmin = useIsAdmin()
const tabs = computed(() => [
  { label: 'Events', icon: 'i-lucide-bell', slot: 'events' as const },
  ...(isAdmin.value ? [{ label: 'Audit log', icon: 'i-lucide-scroll-text', slot: 'audit' as const }] : [])
])
const tab = useTab(tabs)
</script>

<template>
  <AppPage title="Activity">
    <UTabs
      v-model="tab"
      :items="tabs"
      value-key="slot"
      variant="link"
    >
      <template #events>
        <EventList />
      </template>
      <template #audit>
        <AuditTable />
      </template>
    </UTabs>
  </AppPage>
</template>
