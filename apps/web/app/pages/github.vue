<script setup lang="ts">
import type { GitHubStatus, PlatformSettings } from '~/utils/types'

const route = useRoute()
const isAdmin = useIsAdmin()
const { pending, run } = useAction()

// GitHub redirects back here twice: after creating the App (code) and after installing it.
const { code, state, installation_id: installed } = route.query
if (typeof code === 'string' && typeof state === 'string') {
  await run(() => api('/github/app', { method: 'POST', body: { code, state } }), 'GitHub App created. Now install it')
}
const { data: github, refresh } = await useApi<GitHubStatus>('/github')
if (installed && github.value?.connected) {
  await run(() => api('/github/sync', { method: 'POST' }), 'Installation added')
  await refresh()
}
if (Object.keys(route.query).length) await navigateTo('/github', { replace: true })

const { data: settings } = await useApi<PlatformSettings>('/settings')
const organization = ref('')

const connect = () => run(async () => {
  const query = organization.value ? { organization: organization.value } : {}
  const { url, manifest } = await api<{ url: string, manifest: object }>('/github/manifest', { method: 'POST', query })
  // GitHub takes the manifest only as a form post from the browser.
  const form = Object.assign(document.createElement('form'), { method: 'post', action: url })
  form.append(Object.assign(document.createElement('input'), { type: 'hidden', name: 'manifest', value: JSON.stringify(manifest) }))
  document.body.append(form)
  form.submit()
})
const sync = () => run(async () => {
  await api('/github/sync', { method: 'POST' })
  await refresh()
}, 'Synchronised')
async function disconnect() {
  await api('/github/app', { method: 'DELETE' })
  await refresh()
}

const eventColumns = [
  { accessorKey: 'event', header: 'Event' },
  { accessorKey: 'repository', header: 'Repository' },
  { accessorKey: 'result', header: 'Result' },
  { accessorKey: 'created_at', header: 'Received' }
]
</script>

<template>
  <AppPage title="GitHub">
    <template
      v-if="github?.connected"
      #actions
    >
      <UButton
        color="neutral"
        variant="soft"
        icon="i-lucide-refresh-cw"
        label="Sync"
        :loading="pending"
        @click="sync"
      />
      <UButton
        icon="i-lucide-plus"
        label="Add account or repositories"
        :to="github.install_url!"
        external
      />
    </template>

    <UCard
      v-if="!github?.connected"
      class="max-w-2xl"
    >
      <h2 class="font-semibold text-highlighted">
        Connect GitHub
      </h2>
      <p class="mb-4 text-sm text-muted">
        Creates a private GitHub App that belongs to you. It can read code and publish deployment statuses,
        only in the repositories you choose.
      </p>
      <UAlert
        v-if="!settings?.platform_domain"
        color="warning"
        variant="subtle"
        icon="i-lucide-globe"
        title="Set the panel domain first"
        description="GitHub sends events to this server, so it needs a public HTTPS address."
        :actions="[{ label: 'Open settings', to: '/settings' }]"
      />
      <AppForm
        v-else-if="isAdmin"
        :schema="organizationSchema"
        :state="{ organization }"
        class="space-y-4"
        @submit="connect"
      >
        <UFormField
          label="Organization"
          name="organization"
          help="Leave empty to create the App on your personal account"
        >
          <UInput
            v-model="organization"
            placeholder="my-org"
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          icon="i-simple-icons-github"
          label="Create GitHub App"
          :loading="pending"
        />
      </AppForm>
      <p v-else>
        Ask an administrator to connect it.
      </p>
    </UCard>

    <template v-else>
      <div class="flex flex-wrap items-center gap-3">
        <UButton
          color="neutral"
          variant="link"
          icon="i-simple-icons-github"
          :label="github.name!"
          :to="github.html_url!"
          target="_blank"
        />
        <UBadge
          v-for="installation in github.installations"
          :key="installation.id"
          :color="installation.suspended ? 'warning' : 'success'"
          variant="subtle"
          :label="installation.suspended ? `${installation.account} (suspended)` : installation.account"
        />
        <ConfirmButton
          v-if="isAdmin"
          title="Disconnect GitHub"
          description="Pushes stop deploying and private repositories can no longer be built. The App itself stays on GitHub until you delete it there."
          label="Disconnect"
          confirm-label="Disconnect"
          :action="disconnect"
        />
      </div>
      <UAlert
        v-if="!github.installations.length"
        color="info"
        variant="subtle"
        icon="i-lucide-info"
        title="Install the App to choose repositories"
        :actions="[{ label: 'Install on GitHub', to: github.install_url!, external: true }]"
      />
      <h2 class="font-semibold text-highlighted">
        Recent webhooks
      </h2>
      <UTable
        :data="github.events"
        :columns="eventColumns"
        empty="Nothing received yet"
      >
        <template #created_at-cell="{ row }">
          {{ formatAgo(row.original.created_at) }}
        </template>
      </UTable>
    </template>
  </AppPage>
</template>
