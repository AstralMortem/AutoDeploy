<script setup lang="ts">
import type { AppConfig, GitHubRepository } from '~/utils/types'

const state = defineModel<Pick<AppConfig, 'repository' | 'installation_id' | 'branch'>>({ required: true })

const { data: repositories, status, error } = useLazyAsyncData('github-repositories', () => api<GitHubRepository[]>('/github/repositories'))
const branches = ref<string[]>([])
const items = computed(() => (repositories.value ?? []).map(repository => ({
  label: repository.full_name,
  icon: repository.private ? 'i-lucide-lock' : 'i-lucide-book-marked',
  value: repository.full_name
})))

function pick(name: string) {
  const repository = repositories.value!.find(item => item.full_name === name)!
  Object.assign(state.value, { repository: name, installation_id: repository.installation_id, branch: repository.default_branch })
}

watch(() => state.value.repository, async (repository) => {
  branches.value = state.value.branch ? [state.value.branch] : []
  if (!repository) return
  const query = { installation_id: state.value.installation_id, repository }
  branches.value = await api<string[]>('/github/branches', { query }).catch(() => branches.value)
}, { immediate: true })
</script>

<template>
  <UAlert
    v-if="error || (status === 'success' && !repositories?.length)"
    color="info"
    variant="subtle"
    icon="i-simple-icons-github"
    title="No repositories available"
    :description="error ? errorMessage(error) : 'Install the GitHub App on an account first.'"
    :actions="[{ label: 'Connect GitHub', to: '/github' }]"
  />
  <div
    v-else
    class="grid gap-4 sm:grid-cols-2"
  >
    <UFormField
      label="Repository"
      name="repository"
    >
      <USelectMenu
        :model-value="state.repository ?? undefined"
        :items="items"
        value-key="value"
        :loading="status === 'pending'"
        placeholder="Choose a repository"
        virtualize
        class="w-full"
        @update:model-value="pick($event as string)"
      />
    </UFormField>
    <UFormField
      label="Branch"
      name="branch"
    >
      <USelectMenu
        v-model="state.branch as string"
        :items="branches"
        :disabled="!state.repository"
        class="w-full"
      />
    </UFormField>
  </div>
</template>
