<script setup lang="ts">
const { data: status, refresh } = await useApi<{ connected: boolean, proxied: boolean }>('/settings/cloudflare')
const state = reactive({ token: '', proxied: status.value?.proxied ?? false })
const { pending, run } = useAction()

async function save() {
  if (await run(() => api('/settings/cloudflare', { method: 'PUT', body: state }), 'Cloudflare connected')) {
    state.token = ''
    await refresh()
  }
}
async function disconnect() {
  await api('/settings/cloudflare', { method: 'DELETE' })
  await refresh()
}
</script>

<template>
  <AppForm
    :schema="cloudflareSchema"
    :state="state"
    class="max-w-lg space-y-4"
    @submit="save"
  >
    <p class="text-sm text-muted">
      Optional. New domains in your Cloudflare zones get their DNS record automatically. Existing records are
      never changed. The token needs <strong>Zone: Read</strong> and <strong>DNS: Edit</strong>.
    </p>
    <UFormField
      label="API token"
      name="token"
    >
      <UInput
        v-model="state.token"
        type="password"
        autocomplete="off"
        required
        :placeholder="status?.connected ? 'Connected. Enter a token to replace it' : ''"
        class="w-full"
      />
    </UFormField>
    <USwitch
      v-model="state.proxied"
      label="Proxy traffic through Cloudflare"
      description="Set the zone's SSL mode to Full. Flexible causes a redirect loop."
    />
    <div class="flex gap-2">
      <UButton
        type="submit"
        :label="status?.connected ? 'Update' : 'Connect'"
        :loading="pending"
      />
      <ConfirmButton
        v-if="status?.connected"
        title="Disconnect Cloudflare"
        description="Existing DNS records stay, and are no longer removed with their domain."
        label="Disconnect"
        confirm-label="Disconnect"
        :action="disconnect"
      />
    </div>
  </AppForm>
</template>
