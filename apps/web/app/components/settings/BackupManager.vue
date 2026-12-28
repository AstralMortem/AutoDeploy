<script setup lang="ts">
import type { Backup, BackupItem, BackupStatus } from '~/utils/types'

const { data: status, refresh } = await useApi<BackupStatus>('/backups')
usePolling(refresh, 5_000)

const state = reactive({ scheduled: status.value!.settings.hour !== null, hour: status.value!.settings.hour ?? 3, keep: status.value!.settings.keep })
const { pending, run } = useAction()
const save = () => run(() => api('/backups/settings', {
  method: 'PUT', body: { hour: state.scheduled ? state.hour : null, keep: state.keep }
}), 'Saved')
const start = () => run(async () => {
  await api('/backups', { method: 'POST' })
  await refresh()
}, 'Backup started')
const restore = (name: string, item: BackupItem) => run(async () => {
  await api(`/backups/${name}/restore`, { method: 'POST', body: { path: item.path } })
  await refresh()
}, 'Restore started. The result appears in Activity')

const hours = Array.from({ length: 24 }, (_, hour) => ({ label: `${String(hour).padStart(2, '0')}:00 UTC`, value: hour }))
const describe = (backup: Backup) => `${formatTime(backup.created_at)}, ${formatBytes(backup.items.reduce((sum, item) => sum + item.size, 0))}`
const elsewhere = computed(() => {
  const here = new Set(status.value!.backups.map(backup => backup.name))
  return status.value!.remote_backups.filter(backup => !here.has(backup.name))
})
const fetchBackup = (name: string) => run(async () => {
  await api(`/backups/remote/${name}/fetch`, { method: 'POST' })
  await refresh()
}, 'Download started')
const items = computed(() => status.value!.backups.map(backup => ({
  value: backup.name,
  label: describe(backup),
  files: backup.items
})))
const isRestorable = (item: BackupItem) => /^(databases|volumes)\//.test(item.path)
</script>

<template>
  <div class="max-w-3xl space-y-6">
    <p class="text-sm text-muted">
      Contains the platform, application databases, volumes and the encryption key. Not included: Redis and RabbitMQ
      content. They are in <code>backups</code> of the installation directory.
    </p>
    <AppForm
      :schema="backupSchema"
      :state="state"
      class="flex flex-wrap items-end gap-4"
      @submit="save"
    >
      <USwitch
        v-model="state.scheduled"
        label="Every day"
        class="self-center"
      />
      <UFormField label="At">
        <USelect
          v-model="state.hour"
          :items="hours"
          :disabled="!state.scheduled"
          class="w-36"
        />
      </UFormField>
      <UFormField
        label="Backups to keep"
        name="keep"
      >
        <UInputNumber
          v-model="state.keep"
          :min="1"
          :max="365"
          class="w-32"
        />
      </UFormField>
      <UButton
        type="submit"
        color="neutral"
        variant="soft"
        label="Save"
        :loading="pending"
      />
      <UButton
        icon="i-lucide-archive"
        :label="status!.running ? 'Running' : 'Back up now'"
        :loading="status!.running"
        @click="start"
      />
    </AppForm>
    <UAccordion
      v-if="items.length"
      :items="items"
    >
      <template #body="{ item }">
        <ul class="divide-y divide-default">
          <li
            v-for="file in item.files"
            :key="file.path"
            class="flex items-center gap-3 py-2"
          >
            <span class="min-w-0 flex-1 truncate">{{ file.label }}</span>
            <span class="text-muted">{{ formatBytes(file.size) }}</span>
            <ConfirmButton
              v-if="isRestorable(file)"
              title="Restore"
              :description="`Replaces the current content of: ${file.label}. Applications using it stop meanwhile. Newer data is lost.`"
              label="Restore"
              icon="i-lucide-archive-restore"
              phrase="restore"
              :action="() => restore(item.value, file)"
            />
          </li>
        </ul>
      </template>
    </UAccordion>
    <UEmpty
      v-else
      icon="i-lucide-archive"
      title="No backups yet"
    />
    <RemoteBackupsForm
      :remote="status!.remote"
      @saved="refresh()"
    />
    <UCard
      v-if="elsewhere.length"
      title="Only in the bucket"
      description="Fetch one to restore from it. It is removed from this server again after the next backup, if it is too old."
    >
      <ul class="divide-y divide-default text-sm">
        <li
          v-for="backup in elsewhere"
          :key="backup.name"
          class="flex items-center justify-between gap-3 py-2"
        >
          {{ describe(backup) }}
          <UButton
            color="neutral"
            variant="soft"
            size="sm"
            icon="i-lucide-download"
            label="Fetch"
            :disabled="status!.running"
            @click="fetchBackup(backup.name)"
          />
        </li>
      </ul>
    </UCard>
  </div>
</template>
