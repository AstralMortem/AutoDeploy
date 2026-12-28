<script setup lang="ts">
import type { AlertChannel, AlertPolicy, AlertSettings } from '~/utils/types'

const { data: settings, refresh } = await useApi<AlertSettings>('/settings/alerting')
const { pending, run } = useAction()
const edited = ref<AlertChannel | 'new'>()

const policy = (): AlertPolicy => {
  const { paused_until, remind_hours, send_resolved, new_errors, disk_percent } = settings.value!
  return { paused_until, remind_hours, send_resolved, new_errors, disk_percent }
}
const state = reactive(policy())
// Pausing is a button of its own, so it must not save or lose what is typed in the form.
const put = (body: AlertPolicy, message: string) => run(async () => {
  await api('/settings/alerting', { method: 'PUT', body })
  await refresh()
}, message)
const save = () => put({ ...state, paused_until: settings.value!.paused_until }, 'Saved')
const pause = (hours: number) => put(
  { ...policy(), paused_until: hours ? new Date(Date.now() + hours * 3_600_000).toISOString() : null },
  hours ? 'Notifications are paused' : 'Notifications are on'
)
const pausedUntil = computed(() => {
  const until = settings.value?.paused_until
  return until && new Date(until).getTime() > Date.now() ? until : null
})
const pauses = [1, 8, 24].map(hours => ({ label: `${hours} ${hours === 1 ? 'hour' : 'hours'}`, onSelect: () => pause(hours) }))
const reminders = [
  { label: 'Never', value: 0 },
  { label: 'Every hour', value: 1 },
  { label: 'Every 4 hours', value: 4 },
  { label: 'Every day', value: 24 }
]

const columns = [
  { accessorKey: 'name', header: 'Channel' },
  { accessorKey: 'min_level', header: 'Gets' },
  { id: 'actions' }
]
const levelLabel = (channel: AlertChannel) => channelLevels.find(level => level.value === channel.min_level)?.label
const test = (channel: AlertChannel) => run(() => api(`/settings/alerting/channels/${channel.id}/test`, { method: 'POST' }), 'Test sent')
const remove = async (channel: AlertChannel) => {
  await api(`/settings/alerting/channels/${channel.id}`, { method: 'DELETE' })
  await refresh()
}
</script>

<template>
  <div class="space-y-6">
    <UCard
      title="Channels"
      description="Where notifications go. Without a channel, alerts are only in the panel."
    >
      <div class="space-y-4">
        <UAlert
          v-if="pausedUntil"
          color="warning"
          variant="subtle"
          icon="i-lucide-bell-off"
          :title="`Paused until ${formatTime(pausedUntil)}`"
          description="Alerts that are still open then are sent."
          :actions="[{ label: 'Resume now', color: 'neutral', variant: 'subtle', onClick: () => { pause(0) } }]"
        />
        <UTable
          :data="settings?.channels ?? []"
          :columns="columns"
          empty="No channels"
        >
          <template #name-cell="{ row }">
            <span class="flex items-center gap-2 font-medium text-highlighted">
              <UIcon :name="row.original.kind === 'telegram' ? 'i-lucide-send' : 'i-lucide-webhook'" />
              {{ row.original.name }}
            </span>
          </template>
          <template #min_level-cell="{ row }">
            {{ levelLabel(row.original) }}
          </template>
          <template #actions-cell="{ row }">
            <div class="flex justify-end gap-2">
              <UButton
                color="neutral"
                variant="soft"
                size="sm"
                label="Send a test"
                :loading="pending"
                @click="test(row.original)"
              />
              <UButton
                color="neutral"
                variant="ghost"
                size="sm"
                icon="i-lucide-pencil"
                :aria-label="`Edit ${row.original.name}`"
                @click="edited = row.original"
              />
              <ConfirmButton
                title="Delete channel"
                :description="`${row.original.name} gets no more notifications.`"
                :action="() => remove(row.original)"
              />
            </div>
          </template>
        </UTable>
        <div class="flex gap-2">
          <UButton
            icon="i-lucide-plus"
            label="Add channel"
            @click="edited = 'new'"
          />
          <UDropdownMenu
            v-if="!pausedUntil"
            :items="pauses"
          >
            <UButton
              color="neutral"
              variant="soft"
              icon="i-lucide-bell-off"
              label="Pause all"
            />
          </UDropdownMenu>
        </div>
      </div>
    </UCard>

    <UCard
      title="For all alerts"
      description="Failed deployments and backups, crashing applications, unhealthy services and certificate problems are always reported."
    >
      <AppForm
        :schema="alertPolicySchema"
        :state="state"
        class="max-w-lg space-y-4"
        @submit="save"
      >
        <UFormField label="Repeat while an alert is open">
          <USelect
            v-model="state.remind_hours"
            :items="reminders"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Disk is almost full from"
          name="disk_percent"
          help="Percent, from 50 to 99"
        >
          <UInputNumber
            v-model="state.disk_percent"
            :min="50"
            :max="99"
            required
            class="w-full"
          />
        </UFormField>
        <USwitch
          v-model="state.send_resolved"
          label="Also tell when a problem is gone"
        />
        <USwitch
          v-model="state.new_errors"
          label="Tell about new errors of applications"
          description="Also when a resolved error happens again. At most one message every 5 minutes for each application."
        />
        <UButton
          type="submit"
          label="Save"
          :loading="pending"
        />
      </AppForm>
    </UCard>

    <ChannelForm
      v-if="edited"
      :channel="edited === 'new' ? undefined : edited"
      @saved="refresh()"
      @close="edited = undefined"
    />
  </div>
</template>
