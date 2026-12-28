<script setup lang="ts">
import type { Role, User } from '~/utils/types'

const me = useUser()
const { data: users, refresh } = await useApi<User[]>('/users')
const open = ref(false)
const state = reactive({ email: '', password: '', role: 'member' as Role })
const { pending, run } = useAction()
const roles = [{ label: 'Member: only the projects they are added to', value: 'member' }, { label: 'Administrator: every project, users and settings', value: 'admin' }]

const columns = [
  { accessorKey: 'email', header: 'Email' },
  { accessorKey: 'role', header: 'Role' },
  { accessorKey: 'created_at', header: 'Added' },
  { id: 'actions' }
]

async function create() {
  if (await run(() => api('/users', { method: 'POST', body: state }), 'User added')) {
    open.value = false
    Object.assign(state, { email: '', password: '', role: 'member' })
    await refresh()
  }
}

async function setRole(user: User, role: Role) {
  await run(() => api(`/users/${user.id}`, { method: 'PATCH', body: { role } }), 'Role changed')
  await refresh()
}

async function remove(user: User) {
  await api(`/users/${user.id}`, { method: 'DELETE' })
  await refresh()
}
</script>

<template>
  <div class="space-y-4">
    <UModal
      v-model:open="open"
      title="Add user"
      description="Everyone who can deploy can run containers on this server."
    >
      <UButton
        icon="i-lucide-plus"
        label="Add user"
      />
      <template #body>
        <AppForm
          :schema="userSchema"
          :state="state"
          class="space-y-4"
          @submit="create"
        >
          <UFormField
            label="Email"
            name="email"
          >
            <UInput
              v-model="state.email"
              type="email"
              required
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Password"
            name="password"
            help="At least 10 characters"
          >
            <UInput
              v-model="state.password"
              type="password"
              autocomplete="new-password"
              required
              class="w-full"
            />
          </UFormField>
          <UFormField label="Role">
            <USelect
              v-model="state.role"
              :items="roles"
              class="w-full"
            />
          </UFormField>
          <UButton
            type="submit"
            label="Add user"
            :loading="pending"
          />
        </AppForm>
      </template>
    </UModal>

    <UTable
      :data="users"
      :columns="columns"
    >
      <template #role-cell="{ row }">
        <USelect
          :model-value="row.original.role"
          :items="[{ label: 'Member', value: 'member' }, { label: 'Administrator', value: 'admin' }]"
          size="sm"
          :aria-label="`Role of ${row.original.email}`"
          @update:model-value="setRole(row.original, $event as Role)"
        />
      </template>
      <template #created_at-cell="{ row }">
        {{ formatAgo(row.original.created_at) }}
      </template>
      <template #actions-cell="{ row }">
        <div class="flex justify-end">
          <ConfirmButton
            v-if="row.original.id !== me?.id"
            title="Remove user"
            :description="`${row.original.email} is signed out and loses access.`"
            :action="() => remove(row.original)"
          />
        </div>
      </template>
    </UTable>
  </div>
</template>
