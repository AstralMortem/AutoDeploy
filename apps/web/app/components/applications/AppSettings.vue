<script setup lang="ts">
import type { Application } from '~/utils/types'

const props = defineProps<{ app: Application, readonly?: boolean }>()
const emit = defineEmits<{ saved: [] }>()

const config = ref(structuredClone(toAppConfig(toRaw(props.app))))
const deleteVolumes = ref(false)
const { pending, run } = useAction()

async function save() {
  const body = toAppConfig(config.value)
  if (await run(() => api(`/applications/${props.app.id}`, { method: 'PATCH', body }), 'Saved. Deploy to apply')) emit('saved')
}

async function remove() {
  await api(`/applications/${props.app.id}`, { method: 'DELETE', query: { delete_volumes: deleteVolumes.value } })
  await navigateTo(`/projects/${props.app.environment.project.id}?environment=${props.app.environment.id}`)
}
</script>

<template>
  <div class="max-w-3xl space-y-6">
    <AppForm
      :schema="appConfigSchema(config)"
      :state="config"
      class="space-y-4"
      @submit="save"
    >
      <!-- Disables every control inside, also the buttons. -->
      <fieldset
        :disabled="readonly"
        class="min-w-0"
      >
        <AppConfigFields v-model="config" />
      </fieldset>
      <UButton
        v-if="!readonly"
        type="submit"
        label="Save"
        :loading="pending"
      />
    </AppForm>
    <UCard v-if="!readonly">
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p class="font-medium text-highlighted">
            Delete application
          </p>
          <p class="text-sm text-muted">
            Removes its containers, variables and deployment history.
          </p>
          <UCheckbox
            v-if="app.volumes.length"
            v-model="deleteVolumes"
            class="mt-2"
            label="Also delete the data in its volumes"
          />
        </div>
        <ConfirmButton
          title="Delete application"
          :description="deleteVolumes ? 'The data in its volumes is deleted too. This cannot be undone.' : 'This cannot be undone. Volumes are kept.'"
          label="Delete"
          :phrase="app.name"
          :action="remove"
        />
      </div>
    </UCard>
  </div>
</template>
