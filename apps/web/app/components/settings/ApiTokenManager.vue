<script setup lang="ts">
import type { ApiToken } from '~/utils/types'

const { data: tokens, refresh } = await useApi<ApiToken[]>('/tokens')
const open = ref(false)
const created = ref('')
const initial = { name: '', read_only: true, expires_in_days: 90 }
const state = reactive({ ...initial })
const { pending, run } = useAction()

const access = [
  { label: 'Read only', value: true },
  { label: 'Read and write: everything you can do', value: false }
]
const lifetimes = [
  { label: '30 days', value: 30 },
  { label: '90 days', value: 90 },
  { label: '1 year', value: 365 },
  { label: 'Until deleted', value: 0 }
]
const columns = [
  { accessorKey: 'name', header: 'Name' },
  { accessorKey: 'read_only', header: 'Access' },
  { accessorKey: 'last_used_at', header: 'Last used' },
  { accessorKey: 'expires_at', header: 'Expires' },
  { id: 'actions' }
]

const origin = window.location.origin
const mcpCommand = computed(() =>
  `claude mcp add --transport http autodeploy ${origin}/mcp --header "Authorization: Bearer ${created.value}"`)

async function create() {
  await run(async () => {
    const body = { ...state, expires_in_days: state.expires_in_days || null }
    created.value = (await api<{ token: string }>('/tokens', { method: 'POST', body })).token
    await refresh()
  })
}

async function remove(token: ApiToken) {
  await api(`/tokens/${token.id}`, { method: 'DELETE' })
  await refresh()
}

watch(open, (isOpen) => {
  if (!isOpen) return
  created.value = ''
  Object.assign(state, initial)
})
</script>

<template>
  <UCard :ui="{ body: 'space-y-4' }">
    <template #header>
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 class="font-semibold text-highlighted">
            API tokens
          </h2>
          <p class="text-sm text-muted">
            For scripts, CI and AI assistants. A token acts as you, with your role.
          </p>
        </div>
        <UModal
          v-model:open="open"
          :title="created ? 'Copy the token now' : 'New API token'"
          :description="created ? 'It is not shown again.' : 'Give every integration its own token.'"
          :dismissible="!created"
        >
          <UButton
            icon="i-lucide-plus"
            label="New token"
          />
          <template #body>
            <div
              v-if="created"
              class="space-y-4"
            >
              <UFormField label="Token">
                <CopyField :value="created" />
              </UFormField>
              <UFormField label="Connect Claude Code">
                <CopyField :value="mcpCommand" />
              </UFormField>
              <UButton
                label="Done"
                @click="open = false"
              />
            </div>
            <AppForm
              v-else
              :schema="tokenSchema"
              :state="state"
              class="space-y-4"
              @submit="create"
            >
              <UFormField
                label="Name"
                name="name"
                help="Appears in the audit log"
              >
                <UInput
                  v-model="state.name"
                  required
                  placeholder="github-actions"
                  class="w-full"
                />
              </UFormField>
              <UFormField label="Access">
                <USelect
                  v-model="state.read_only"
                  :items="access"
                  class="w-full"
                />
              </UFormField>
              <UFormField label="Valid for">
                <USelect
                  v-model="state.expires_in_days"
                  :items="lifetimes"
                  class="w-full"
                />
              </UFormField>
              <UButton
                type="submit"
                label="Create token"
                :loading="pending"
              />
            </AppForm>
          </template>
        </UModal>
      </div>
    </template>

    <UTable
      :data="tokens ?? []"
      :columns="columns"
      empty="No tokens yet"
    >
      <template #read_only-cell="{ row }">
        {{ row.original.read_only ? 'Read only' : 'Read and write' }}
      </template>
      <template #last_used_at-cell="{ row }">
        {{ row.original.last_used_at ? formatAgo(row.original.last_used_at) : 'Never' }}
      </template>
      <template #expires_at-cell="{ row }">
        {{ row.original.expires_at ? formatAgo(row.original.expires_at) : 'Never' }}
      </template>
      <template #actions-cell="{ row }">
        <div class="flex justify-end">
          <ConfirmButton
            title="Delete token"
            :description="`Whatever uses ${row.original.name} loses access at once.`"
            :action="() => remove(row.original)"
          />
        </div>
      </template>
    </UTable>

    <div class="grid gap-4 sm:grid-cols-2">
      <UFormField label="API address">
        <CopyField :value="`${origin}/api/v1`" />
        <template #help>
          <ULink
            to="/api/docs"
            external
            target="_blank"
          >
            All endpoints
          </ULink>
        </template>
      </UFormField>
      <UFormField
        label="MCP server address"
        help="Streamable HTTP, with the token as Bearer in the Authorization header"
      >
        <CopyField :value="`${origin}/mcp`" />
      </UFormField>
    </div>
  </UCard>
</template>
