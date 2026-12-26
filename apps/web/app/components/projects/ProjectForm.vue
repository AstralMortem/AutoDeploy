<script setup lang="ts">
import type { AppConfig, Blueprint } from '~/utils/types'

const open = ref(false)
const kind = ref('github')
const kinds = [
  { label: 'From GitHub', value: 'github', icon: 'i-simple-icons-github' },
  { label: 'Empty', value: 'empty', icon: 'i-lucide-folder' }
]
const state = reactive({ name: '', description: '' })
const { pending, run } = useAction()

const repository = ref<Pick<AppConfig, 'repository' | 'installation_id' | 'branch'>>({ repository: null, installation_id: null, branch: null })
const secrets = ref<Record<string, string>>({})
const { data: blueprint, status, error, execute, clear } = useLazyAsyncData('github-blueprint', () => api<Blueprint>('/github/blueprint', { query: repository.value }), { immediate: false })

watch(() => [repository.value.repository, repository.value.branch], ([name, branch], [previous]) => {
  clear()
  secrets.value = {}
  if (!name || !branch) return
  // Follows the repository until the user types a name.
  if (!state.name || state.name === previous?.split('/')[1]) state.name = name.split('/')[1]!
  execute()
})

function submit() {
  return run(async () => {
    const project = kind.value === 'github'
      ? await api<{ id: string }>('/github/projects', { method: 'POST', body: { ...state, ...repository.value, secrets: secrets.value } })
      : await api<{ id: string }>('/projects', { method: 'POST', body: state })
    await navigateTo(`/projects/${project.id}`)
  })
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="New project"
    :description="kind === 'github' ? 'Everything the autodeploy.yaml of a repository describes, created and deployed.' : 'Starts with a production environment.'"
  >
    <UButton
      icon="i-lucide-plus"
      label="New project"
    />
    <template #body>
      <UForm
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <UTabs
          v-model="kind"
          :items="kinds"
          :content="false"
          color="neutral"
          aria-label="Start from"
        />
        <template v-if="kind === 'github'">
          <RepositoryFields v-model="repository" />
          <UAlert
            v-if="error"
            color="warning"
            variant="subtle"
            icon="i-lucide-file-warning"
            :title="error.statusCode === 404 ? 'No autodeploy.yaml' : 'This repository cannot be used yet'"
            :description="errorMessage(error)"
            :actions="[{ label: 'How to write the file', to: 'https://github.com/AstralMortem/AutoDeploy/blob/main/docs/autodeploy-yaml.md', target: '_blank' }]"
          />
          <USkeleton
            v-else-if="status === 'pending'"
            class="h-24"
          />
          <template v-else-if="blueprint">
            <BlueprintSummary :blueprint="blueprint" />
            <UFormField
              v-for="name in blueprint.secrets"
              :key="name"
              :label="name"
              :name="name"
            >
              <UInput
                v-model="secrets[name]"
                type="password"
                autocomplete="off"
                required
                class="w-full"
              />
            </UFormField>
          </template>
        </template>
        <UFormField
          label="Name"
          name="name"
        >
          <UInput
            v-model="state.name"
            required
            maxlength="64"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Description"
          name="description"
        >
          <UInput
            v-model="state.description"
            maxlength="500"
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          :label="kind === 'github' ? 'Create and deploy' : 'Create'"
          :disabled="kind === 'github' && !blueprint"
          :loading="pending"
        />
      </UForm>
    </template>
  </UModal>
</template>
