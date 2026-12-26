<script setup lang="ts">
import type { RepositoryRef } from '~/utils/types'

const open = ref(false)
const kind = ref('github')
const kinds = [
  { label: 'From GitHub', value: 'github', icon: 'i-simple-icons-github' },
  { label: 'Empty', value: 'empty', icon: 'i-lucide-folder' }
]
const state = reactive({ name: '', description: '' })
const { pending, run } = useAction()

const repository = ref<RepositoryRef>({ repository: null, installation_id: null, branch: null })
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
          :disabled="kind === 'github' && !ready"
          :loading="pending"
        />
      </UForm>
    </template>
  </UModal>
</template>
