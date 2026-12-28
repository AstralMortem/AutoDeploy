<script setup lang="ts">
import type { AccessLevel, ProjectMember, User } from '~/utils/types'

const props = defineProps<{ projectId: string }>()
const url = `/projects/${props.projectId}/members`
const { data: members, refresh } = await useApi<ProjectMember[]>(url)
const { data: users } = await useApi<User[]>('/users')
const levels = [{ label: 'Viewer: looks only', value: 'viewer' }, { label: 'Editor: changes and deploys', value: 'editor' }]
const columns = [{ accessorKey: 'email', header: 'Email' }, { accessorKey: 'level', header: 'Access' }, { id: 'actions' }]
const others = computed(() => (users.value ?? [])
  .filter(user => user.role === 'member' && !members.value?.some(item => item.user_id === user.id))
  .map(user => ({ label: user.email, value: user.id })))

const state = reactive({ user: undefined as string | undefined, level: 'viewer' as AccessLevel })
const { pending, run } = useAction()

const setLevel = (user: string, level: AccessLevel) => run(async () => {
  await api(`${url}/${user}`, { method: 'PUT', body: { level } })
  state.user = undefined
  await refresh()
}, 'Access saved')

async function remove(user: string) {
  await api(`${url}/${user}`, { method: 'DELETE' })
  await refresh()
}
</script>

<template>
  <section class="space-y-3">
    <div>
      <h2 class="font-semibold text-highlighted">
        Members
      </h2>
      <p class="text-sm text-muted">
        Other members do not see this project. Administrators always do.
      </p>
    </div>
    <UTable
      :data="members"
      :columns="columns"
      empty="Only administrators see this project"
    >
      <template #level-cell="{ row }">
        <USelect
          :model-value="row.original.level"
          :items="levels"
          :aria-label="`Access of ${row.original.email}`"
          class="w-60"
          @update:model-value="setLevel(row.original.user_id, $event as AccessLevel)"
        />
      </template>
      <template #actions-cell="{ row }">
        <div class="flex justify-end">
          <ConfirmButton
            title="Remove from the project"
            :description="`${row.original.email} no longer sees this project.`"
            confirm-label="Remove"
            :action="() => remove(row.original.user_id)"
          />
        </div>
      </template>
    </UTable>
    <AppForm
      v-if="others.length"
      :schema="memberSchema"
      class="flex flex-wrap items-start gap-2"
      :state="state"
      @submit="setLevel(state.user!, state.level)"
    >
      <UFormField name="user">
        <USelect
          v-model="state.user"
          :items="others"
          placeholder="Choose a user"
          aria-label="User"
          class="w-60"
        />
      </UFormField>
      <USelect
        v-model="state.level"
        :items="levels"
        aria-label="Access"
        class="w-60"
      />
      <UButton
        type="submit"
        icon="i-lucide-plus"
        label="Add"
        :loading="pending"
      />
    </AppForm>
  </section>
</template>
