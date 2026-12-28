<script setup lang="ts">
import type { CatalogEntry, InstalledApplication, Project } from '~/utils/types'

const props = defineProps<{ entry: CatalogEntry, environmentId?: string }>()
const emit = defineEmits<{ close: [] }>()

const NEW = 'new'
const reserved = ['postgres', 'mysql', 'mongodb', 'redis', 'rabbitmq']
const { data: projects } = useApi<Project[]>('/projects')
const places = computed(() => [
  { label: 'A new project', value: NEW },
  ...(projects.value ?? []).flatMap(project => project.environments
    .filter(item => !item.preview_number)
    .map(item => ({ label: `${project.name} / ${item.name}`, value: item.id })))
])
const state = reactive({
  name: reserved.includes(props.entry.id) ? `${props.entry.id}-server` : props.entry.id,
  place: props.environmentId ?? NEW
})
const { pending, run } = useAction()
const installed = ref<InstalledApplication>()

const submit = () => run(async () => {
  const body = { name: state.name, environment_id: state.place === NEW ? null : state.place }
  installed.value = await api<InstalledApplication>(`/catalog/${props.entry.id}`, { method: 'POST', body })
})
</script>

<template>
  <UModal
    :open="true"
    :title="installed ? `${entry.title} is being deployed` : `Install ${entry.title}`"
    :description="installed ? undefined : `${entry.images.join(', ')}, up to ${entry.memory_mb} MB of memory`"
    :dismissible="!installed"
    @update:open="emit('close')"
  >
    <template #body>
      <div
        v-if="installed"
        class="space-y-4"
      >
        <p>{{ installed.login }}</p>
        <template v-if="Object.keys(installed.secrets).length">
          <UFormField
            v-for="(value, key) in installed.secrets"
            :key="key"
            :label="String(key)"
          >
            <CopyField :value="value" />
          </UFormField>
          <UAlert
            color="warning"
            variant="subtle"
            icon="i-lucide-triangle-alert"
            title="Copy this now. It is not shown again"
          />
        </template>
        <UButton
          label="Open the project"
          :to="`/projects/${installed.project_id}`"
        />
      </div>
      <UForm
        v-else
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <UFormField
          label="Name"
          name="name"
          help="Other applications in the environment reach it at this hostname"
        >
          <UInput
            v-model="state.name"
            required
            pattern="[a-z]([a-z0-9\-]{0,38}[a-z0-9])?"
            title="Lowercase letters, digits and dashes"
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Where"
          name="place"
        >
          <USelect
            v-model="state.place"
            :items="places"
            class="w-full"
          />
        </UFormField>
        <p
          v-if="entry.services.length"
          class="text-sm text-muted"
        >
          Gets its own database on the shared {{ entry.services.map(kind => resourceKinds[kind].label).join(' and ') }}, which must be installed.
        </p>
        <UButton
          type="submit"
          label="Install"
          :loading="pending"
        />
      </UForm>
    </template>
  </UModal>
</template>
