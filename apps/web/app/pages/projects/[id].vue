<script setup lang="ts">
import type { Environment, Project } from '~/utils/types'

const route = useRoute()
const id = route.params.id as string
const { data: project, refresh, error } = await useApi<Project>(`/projects/${id}`)
if (error.value) throw createError({ statusCode: 404, message: 'Project not found', fatal: true })
usePolling(refresh, 5_000)
const isAdmin = useIsAdmin()
const canEdit = computed(() => project.value!.can_edit)

const selected = ref((route.query.environment as string) || project.value!.environments[0]?.id)
const environment = computed(() => project.value!.environments.find(item => item.id === selected.value))
const tabs = computed(() => project.value!.environments.map(item => ({ label: item.name, value: item.id, icon: item.preview_number ? 'i-lucide-git-pull-request' : 'i-lucide-layers' })))

const adding = ref(false)
const name = ref('')
const { pending, run } = useAction()

async function addEnvironment() {
  await run(async () => {
    const created = await api<Environment>(`/projects/${id}/environments`, { method: 'POST', body: { name: name.value } })
    await refresh()
    selected.value = created.id
    adding.value = false
    name.value = ''
  })
}

const setPreviews = (enabled: boolean) => run(async () => {
  await api(`/environments/${selected.value}`, { method: 'PATCH', body: { previews_enabled: enabled } })
  await refresh()
})
const isExpired = computed(() => !!environment.value?.expires_at && new Date(environment.value.expires_at).getTime() <= Date.now())

async function removeEnvironment() {
  await api(`/environments/${selected.value}`, { method: 'DELETE' })
  await refresh()
  selected.value = project.value!.environments[0]?.id
}

async function removeProject() {
  await api(`/projects/${id}`, { method: 'DELETE' })
  await navigateTo('/projects')
}

const columns = [{ accessorKey: 'name', header: 'Application' }, { id: 'status', header: 'Status' }, { accessorKey: 'port', header: 'Port' }]
</script>

<template>
  <AppPage :title="project!.name">
    <template
      v-if="isAdmin"
      #actions
    >
      <ConfirmButton
        title="Delete project"
        description="Only possible once its applications are deleted."
        label="Delete"
        :phrase="project!.name"
        :action="removeProject"
      />
    </template>

    <div class="flex flex-wrap items-center gap-2">
      <UTabs
        v-model="selected"
        :items="tabs"
        :content="false"
        color="neutral"
        aria-label="Environments"
      />
      <UPopover
        v-if="canEdit"
        v-model:open="adding"
      >
        <UButton
          color="neutral"
          variant="ghost"
          icon="i-lucide-plus"
          label="Environment"
        />
        <template #content>
          <AppForm
            :schema="environmentSchema"
            :state="{ name }"
            class="flex max-w-xs items-start gap-2 p-3"
            @submit="addEnvironment"
          >
            <UFormField name="name">
              <UInput
                v-model="name"
                placeholder="staging"
                aria-label="Environment name"
                required
                autofocus
              />
            </UFormField>
            <UButton
              type="submit"
              label="Add"
              :loading="pending"
            />
          </AppForm>
        </template>
      </UPopover>
      <ConfirmButton
        v-if="environment && canEdit"
        title="Delete environment"
        :description="environment.preview_number ? 'Its applications and databases are deleted too.' : 'Only possible once its applications are deleted.'"
        :action="removeEnvironment"
      />
    </div>
    <UAlert
      v-if="environment?.preview_number"
      :color="isExpired ? 'warning' : 'info'"
      variant="subtle"
      icon="i-lucide-git-pull-request"
      :title="`Preview of pull request #${environment.preview_number} in ${environment.preview_repository}`"
      :description="isExpired ? 'Being deleted.' : `Deleted when the pull request closes, or ${formatAgo(environment.expires_at!)} without new commits. Its databases started empty.`"
      :actions="[{ label: 'Open on GitHub', to: `https://github.com/${environment.preview_repository}/pull/${environment.preview_number}`, target: '_blank' }]"
    />
    <USwitch
      v-else-if="environment && canEdit"
      :model-value="environment.previews_enabled"
      label="Create previews for pull requests"
      description="Each pull request gets a copy of this environment, including its variables, with its own empty databases. Forks get none."
      @update:model-value="setPreviews"
    />

    <template v-if="environment">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="font-semibold text-highlighted">
          Applications in {{ environment.name }}
        </h2>
        <div class="flex flex-wrap gap-2">
          <ExportMenu
            :url="`/github/environments/${environment.id}/export`"
            :formats="[{ label: 'autodeploy.yaml', value: 'autodeploy' }, { label: 'docker-compose.yml', value: 'compose' }]"
          />
          <ApplyBlueprint
            v-if="canEdit && !environment.preview_number"
            :key="environment.id"
            :environment="environment"
            @applied="refreshNuxtData()"
          />
          <UButton
            v-if="canEdit && !environment.preview_number"
            icon="i-lucide-store"
            label="From the catalog"
            color="neutral"
            variant="soft"
            :to="`/catalog?environment=${environment.id}`"
          />
          <UButton
            v-if="canEdit"
            icon="i-lucide-plus"
            label="New application"
            :to="`/applications/new?environment=${environment.id}`"
          />
        </div>
      </div>
      <UTable
        :data="environment.applications"
        :columns="columns"
        empty="No applications yet"
      >
        <template #name-cell="{ row }">
          <ULink
            :to="`/applications/${row.original.id}`"
            class="font-medium text-highlighted"
          >
            {{ row.original.name }}
          </ULink>
        </template>
        <template #status-cell="{ row }">
          <StatusBadge :status="row.original.deleting ? 'deleting' : row.original.runtime_status" />
        </template>
        <template #port-cell="{ row }">
          {{ row.original.port ?? 'none (worker)' }}
        </template>
      </UTable>

      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="font-semibold text-highlighted">
          Databases, caches and queues
        </h2>
        <ResourceForm
          v-if="canEdit"
          :environment-id="environment.id"
          @created="refreshNuxtData()"
        />
      </div>
      <ResourceTable
        :key="environment.id"
        :environment-id="environment.id"
        :readonly="!canEdit"
      />
    </template>
    <ProjectMembers
      v-if="isAdmin"
      :project-id="id"
    />
  </AppPage>
</template>
