<script setup lang="ts">
import type { PlatformSettings } from '~/utils/types'

const { data } = await useApi<PlatformSettings>('/settings')
const state = reactive({ ...data.value! })
const { pending, run } = useAction()

function save() {
  // Empty inputs mean "not set"; the API expects null for that.
  const body = Object.fromEntries(Object.entries(state).map(([key, value]) => [key, value || null]))
  return run(() => api('/settings', { method: 'PUT', body }), 'Settings saved')
}

const fields = [
  { name: 'platform_name', label: 'Platform name' },
  { name: 'platform_domain', label: 'Panel domain', placeholder: 'panel.example.com', help: 'Once its DNS record leads here, the panel answers only on this domain, over HTTPS.' },
  { name: 'apps_domain', label: 'Applications domain', placeholder: 'apps.example.com', help: 'Needs a wildcard DNS record. Applications get their own subdomain.' },
  { name: 'server_ip', label: 'Server public IP', placeholder: '203.0.113.10', help: 'Used to check and create DNS records.' }
] as const
</script>

<template>
  <AppForm
    :schema="platformSchema"
    :state="state"
    class="max-w-lg space-y-4"
    @submit="save"
  >
    <UFormField
      v-for="field in fields"
      :key="field.name"
      :label="field.label"
      :name="field.name"
      :help="'help' in field ? field.help : undefined"
    >
      <UInput
        v-model="state[field.name] as string"
        :placeholder="'placeholder' in field ? field.placeholder : undefined"
        :required="field.name === 'platform_name'"
        class="w-full"
      />
    </UFormField>
    <UButton
      type="submit"
      label="Save"
      :loading="pending"
    />
  </AppForm>
</template>
