<script setup lang="ts">
definePageMeta({ middleware: () => useIsAdmin().value ? undefined : navigateTo('/') })

const tabs = [
  { label: 'Platform', icon: 'i-lucide-sliders-horizontal', slot: 'platform' as const },
  { label: 'Cloudflare', icon: 'i-lucide-cloud', slot: 'cloudflare' as const },
  { label: 'Backups', icon: 'i-lucide-archive-restore', slot: 'backups' as const },
  { label: 'Users', icon: 'i-lucide-users', slot: 'users' as const }
]
const tab = useTab(tabs)
</script>

<template>
  <AppPage title="Settings">
    <UTabs
      v-model="tab"
      :items="tabs"
      value-key="slot"
      variant="link"
    >
      <template #platform>
        <PlatformForm />
      </template>
      <template #cloudflare>
        <CloudflareForm />
      </template>
      <template #backups>
        <BackupManager />
      </template>
      <template #users>
        <UserManager />
      </template>
    </UTabs>
  </AppPage>
</template>
