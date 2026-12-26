<script setup lang="ts">
const tabs = [
  { label: 'Platform', icon: 'i-lucide-sliders-horizontal', slot: 'platform' as const },
  { label: 'Cloudflare', icon: 'i-lucide-cloud', slot: 'cloudflare' as const },
  { label: 'Backups', icon: 'i-lucide-archive-restore', slot: 'backups' as const },
  { label: 'Notifications', icon: 'i-lucide-bell-ring', slot: 'notifications' as const },
  { label: 'Users', icon: 'i-lucide-users', slot: 'users' as const }
]
</script>

<template>
  <AppPage title="Settings">
    <UTabs
      :items="tabs"
      variant="link"
      :ui="{ content: 'pt-4' }"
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
      <template #notifications>
        <NotificationForm />
      </template>
      <template #users>
        <UserManager />
      </template>
    </UTabs>
  </AppPage>
</template>
