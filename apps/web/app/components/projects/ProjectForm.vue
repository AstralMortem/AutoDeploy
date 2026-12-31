<script setup lang="ts">
import type { RepositoryRef } from '~/utils/types'

// A "Deploy to AutoDeploy" button leads to /projects?repository=owner/name&branch=main.
const { repository: linked, branch } = useRoute().query
const open = ref(!!linked)
const kind = ref('github')
const kinds = [
  { label: 'GitHub', value: 'github', icon: 'i-simple-icons-github' },
  { label: 'Empty', value: 'empty', icon: 'i-lucide-folder' },
  { label: 'Compose', value: 'compose', icon: 'i-lucide-container' }
]
const descriptions: Record<string, string> = {
  github: 'Everything the autodeploy.yaml of a repository describes, created and deployed.',
  empty: 'Starts with a production environment.',
  compose: 'Turns a docker-compose.yml into an autodeploy.yaml for your repository.'
}
const state = reactive({ name: linked ? String(linked).split('/')[1] ?? '' : '', description: '' })
const { pending, run } = useAction()

const repository = ref<RepositoryRef>({ repository: linked ? String(linked) : null, installation_id: null, branch: linked ? String(branch || 'HEAD') : null })
const secrets = ref<Record<string, string>>({})
const ready = ref(false)

watch(() => repository.value.repository, (name, previous) => {
  // Follows the repository until the user types a name.
  if (name && (!state.name || state.name === previous?.split('/')[1])) state.name = name.split('/')[1]!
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
    :description="descriptions[kind]"
  >
    <UButton
      icon="i-lucide-plus"
      label="New project"
    />
    <template #body>
      <UTabs
        v-model="kind"
        :items="kinds"
        :content="false"
        color="neutral"
        aria-label="Start from"
        class="mb-4"
      />
      <ComposeConverter v-if="kind === 'compose'" />
      <AppForm
        v-else
        :schema="projectSchema"
        :state="{ ...state, secrets: kind === 'github' ? secrets : {} }"
        class="space-y-4"
        @submit="submit"
      >
        <BlueprintFields
          v-if="kind === 'github'"
          v-model:repository="repository"
          v-model:secrets="secrets"
          v-model:ready="ready"
          url="/github/blueprint"
        />
        <UFormField
          label="Name"
          name="name"
        >
          <UInput
            v-model="state.name"
            required
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Description"
          name="description"
        >
          <UInput
            v-model="state.description"
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          :label="kind === 'github' ? 'Create and deploy' : 'Create'"
          :disabled="kind === 'github' && !ready"
          :loading="pending"
        />
      </AppForm>
    </template>
  </UModal>
</template>
