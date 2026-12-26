<script setup lang="ts">
import type { AppConfig, GitHubRepository } from '~/utils/types'

const state = defineModel<AppConfig>({ required: true })

const sources = [
  { label: 'GitHub repository', value: 'github', icon: 'i-simple-icons-github' },
  { label: 'Public Git URL', value: 'git', icon: 'i-lucide-git-branch' },
  { label: 'Prebuilt image', value: 'image', icon: 'i-lucide-package' }
]

const { data: repositories, status, error, execute } = useLazyAsyncData('github-repositories', () => api<GitHubRepository[]>('/github/repositories'), { immediate: false })
const branches = ref<string[]>([])
const items = computed(() => (repositories.value ?? []).map(repository => ({
  label: repository.full_name,
  icon: repository.private ? 'i-lucide-lock' : 'i-lucide-book-marked',
  value: repository.full_name
})))

watch(() => state.value.source, (source) => {
  if (source === 'github' && !repositories.value) execute()
}, { immediate: true })

function pick(name: string) {
  const repository = repositories.value!.find(item => item.full_name === name)!
  Object.assign(state.value, { repository: name, installation_id: repository.installation_id, branch: repository.default_branch })
}

watch(() => state.value.source === 'github' && state.value.repository, async (repository) => {
  branches.value = state.value.branch ? [state.value.branch] : []
  if (!repository) return
  const query = { installation_id: state.value.installation_id, repository }
  branches.value = await api<string[]>('/github/branches', { query }).catch(() => branches.value)
}, { immediate: true })
</script>

<template>
  <div class="space-y-4">
    <UFormField label="Source">
      <UTabs
        v-model="state.source"
        :items="sources"
        :content="false"
        color="neutral"
      />
    </UFormField>

    <UFormField
      v-if="state.source === 'image'"
      label="Image"
      name="image"
      help="For example nginx:alpine or ghcr.io/owner/app:1.2"
    >
      <UInput
        v-model="state.image as string"
        required
        class="w-full"
      />
    </UFormField>

    <template v-else-if="state.source === 'github'">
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
      <USwitch
        v-model="state.auto_deploy"
        label="Deploy on push"
        description="Every push to this branch starts a deployment."
      />
      <UFormField
        v-if="state.auto_deploy"
        label="Only when these paths change"
        name="watch_paths"
        help="For monorepos. Globs from the repository root, such as apps/api/**. Empty: every push deploys."
      >
        <UInputTags
          v-model="state.watch_paths"
          placeholder="apps/api/**"
          add-on-blur
          class="w-full font-mono"
        />
      </UFormField>
    </template>

    <div
      v-else
      class="grid gap-4 sm:grid-cols-[1fr_12rem]"
    >
      <UFormField
        label="Repository URL"
        name="git_url"
        help="Public repositories only"
      >
        <UInput
          v-model="state.git_url as string"
          type="url"
          placeholder="https://gitlab.com/group/project.git"
          required
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Branch"
        name="branch"
      >
        <UInput
          v-model="state.branch as string"
          placeholder="main"
          required
          class="w-full"
        />
      </UFormField>
    </div>
  </div>
</template>
