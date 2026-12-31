<script setup lang="ts">
import type { Application, Environment, RepositoryRef } from '~/utils/types'

const props = defineProps<{ environment: Environment }>()
const emit = defineEmits<{ applied: [] }>()

const open = ref(false)
const repository = ref<RepositoryRef>({ repository: null, installation_id: null, branch: null })
const secrets = ref<Record<string, string>>({})
const ready = ref(false)
const { pending, run } = useAction()

// Starts with the repository that the applications here are built from.
watch(open, async (isOpen) => {
  if (!isOpen || repository.value.repository) return
  const apps = await Promise.all(props.environment.applications.map(app => api<Application>(`/applications/${app.id}`).catch(() => null)))
  if (repository.value.repository) return
  const app = apps.find(item => item?.source === 'github')
  if (app) {
    repository.value = { repository: app.repository, installation_id: app.installation_id, branch: app.branch }
    return
  }
  const git = apps.find(item => item?.git_url?.startsWith('https://github.com/'))
  if (git) repository.value = { repository: git.git_url!.slice('https://github.com/'.length).replace(/\.git$/, ''), installation_id: null, branch: git.branch }
})

async function submit() {
  const body = { ...repository.value, secrets: secrets.value }
  if (await run(() => api(`/github/environments/${props.environment.id}/blueprint`, { method: 'POST', body }), 'Recreating. Follow it under Deployments')) {
    open.value = false
    emit('applied')
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="Recreate from autodeploy.yaml"
    :description="`Applies the file as it is now to ${environment.name}, and deploys every application in it again.`"
  >
    <UButton
      icon="i-lucide-refresh-cw"
      label="Recreate from file"
      color="neutral"
      variant="soft"
    />
    <template #body>
      <AppForm
        :schema="blueprintSchema"
        :state="{ secrets }"
        class="space-y-4"
        @submit="submit"
      >
        <BlueprintFields
          v-model:repository="repository"
          v-model:secrets="secrets"
          v-model:ready="ready"
          :url="`/github/environments/${environment.id}/blueprint`"
        />
        <UAlert
          color="warning"
          variant="subtle"
          icon="i-lucide-triangle-alert"
          title="Settings changed in the panel are overwritten"
          description="The file decides the settings of the applications, dashboards and alert rules it lists. Stopped ones start again. Databases keep their data, and nothing is deleted."
        />
        <UButton
          type="submit"
          label="Recreate and deploy"
          :disabled="!ready"
          :loading="pending"
        />
      </AppForm>
    </template>
  </UModal>
</template>
