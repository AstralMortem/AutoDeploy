<script setup lang="ts">
const isAdmin = useIsAdmin()
const tabs = computed(() => [
  { label: 'Events', icon: 'i-lucide-bell', slot: 'events' as const },
  ...(isAdmin.value ? [{ label: 'Audit log', icon: 'i-lucide-scroll-text', slot: 'audit' as const }] : [])
])
</script>

<template>
  <AppPage title="Activity">
    <UTabs
      :items="tabs"
      variant="link"
      :ui="{ content: 'pt-4' }"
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
