<script setup lang="ts">
import type { Application, Domain, PlatformSettings } from '~/utils/types'

const props = defineProps<{ app: Application, readonly?: boolean }>()
const url = `/applications/${props.app.id}/domains`
const { data: domains, refresh } = await useApi<Domain[]>(url)
const { data: settings } = await useApi<PlatformSettings>('/settings')
usePolling(refresh, 5_000)

const state = reactive({ hostname: '', https: true })
const { pending, run } = useAction()

async function add(hostname: string | null) {
  if (await run(() => api(url, { method: 'POST', body: { hostname, https: state.https } }), 'Domain added')) {
    state.hostname = ''
    await refresh()
  }
}
async function remove(domain: Domain) {
  await api(`/domains/${domain.id}`, { method: 'DELETE' })
  await refresh()
}
const address = (domain: Domain) => `${domain.https && domain.verified ? 'https' : 'http'}://${domain.hostname}`
</script>

<template>
  <UEmpty
    v-if="!app.port"
    icon="i-lucide-globe"
    title="Nothing to route"
    description="This application has no port. Set one in Settings to give it a domain."
  />
  <div
    v-else
    class="max-w-3xl space-y-4"
  >
    <AppForm
      v-if="!readonly"
      :schema="domainSchema"
      :state="state"
      class="flex flex-wrap items-start gap-2"
      @submit="add(state.hostname)"
    >
      <UFormField
        name="hostname"
        class="w-full sm:w-auto sm:flex-1"
      >
        <UInput
          v-model="state.hostname"
          placeholder="shop.example.com"
          aria-label="Hostname"
          required
          class="w-full"
        />
      </UFormField>
      <USwitch
        v-model="state.https"
        label="HTTPS"
        class="h-8 items-center"
      />
      <UButton
        type="submit"
        label="Add domain"
        :loading="pending"
      />
      <UButton
        v-if="settings?.apps_domain"
        color="neutral"
        variant="soft"
        icon="i-lucide-sparkles"
        label="Generate"
        @click="add(null)"
      />
    </AppForm>

    <UCard
      v-for="domain in domains"
      :key="domain.id"
    >
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
        <ULink
          :to="address(domain)"
          target="_blank"
          class="min-w-0 break-all font-medium text-highlighted"
        >
          {{ domain.hostname }}
        </ULink>
        <UBadge
          :color="domain.verified ? 'success' : 'warning'"
          variant="subtle"
          :label="domain.verified ? (domain.https ? 'HTTPS' : 'HTTP') : 'Waiting for DNS'"
        />
        <div
          v-if="!readonly"
          class="ms-auto"
        >
          <ConfirmButton
            title="Remove domain"
            :description="`${domain.hostname} stops leading to this application.`"
            confirm-label="Remove"
            :action="() => remove(domain)"
          />
        </div>
      </div>
      <div
        v-if="!domain.verified"
        class="mt-3 space-y-1 text-sm text-muted"
      >
        <p v-if="domain.message">
          {{ domain.message }}
        </p>
        <p>
          Create this DNS record. It is checked every minute; the certificate follows automatically.
        </p>
        <p class="font-mono text-xs text-default break-words">
          {{ domain.hostname }}. A {{ settings?.server_ip ?? '<this server\'s public IP>' }}
        </p>
      </div>
    </UCard>
    <p
      v-if="!domains?.length"
      class="text-sm text-muted"
    >
      Without a domain, only applications in the same environment can reach this one, at
      <code>{{ app.name }}:{{ app.port }}</code>.
    </p>
  </div>
</template>
