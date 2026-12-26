<script setup lang="ts">
const { data: status, refresh } = await useApi<{ configured: boolean }>('/settings/notifications')
const state = reactive({ webhook_url: '' })
const { pending, run } = useAction()

const save = () => run(async () => {
  await api('/settings/notifications', { method: 'PUT', body: state })
  state.webhook_url = ''
  await refresh()
}, 'Saved')
const test = () => run(() => api('/settings/notifications/test', { method: 'POST' }), 'Test sent')
const remove = () => run(async () => {
  await api('/settings/notifications', { method: 'DELETE' })
  await refresh()
}, 'Notifications turned off')
</script>

<template>
  <UForm
    :state="state"
    class="max-w-lg space-y-4"
    @submit="save"
  >
    <p class="text-sm text-muted">
      Failed deployments and backups, crashing applications, a full disk, unhealthy services and certificate
      problems are posted as JSON to this URL. Works with Slack, Discord, Mattermost and Google Chat webhooks.
    </p>
    <UFormField
      label="Webhook URL"
      name="webhook_url"
    >
      <UInput
        v-model="state.webhook_url"
        type="url"
        required
        autocomplete="off"
        :placeholder="status?.configured ? 'Configured. Enter a URL to replace it' : 'https://hooks.slack.com/services/...'"
        class="w-full"
      />
    </UFormField>
    <div class="flex gap-2">
      <UButton
        type="submit"
        label="Save"
        :loading="pending"
      />
      <template v-if="status?.configured">
        <UButton
          color="neutral"
          variant="soft"
          label="Send a test"
          @click="test"
        />
        <UButton
          color="error"
          variant="soft"
          label="Turn off"
          @click="remove"
        />
      </template>
    </div>
  </UForm>
</template>
