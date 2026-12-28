<script setup lang="ts">
import { useEventListener } from '@vueuse/core'
import { ConfirmModal } from '#components'
import type { Dashboard } from '~/utils/types'

const route = useRoute()
const id = route.params.id as string
const isAdmin = useIsAdmin()
const { data: dashboard, refresh, error } = await useApi<Dashboard>(`/dashboards/${id}`)
if (error.value) throw createError({ statusCode: 404, message: 'Dashboard not found', fatal: true })

const hours = ref(1)
const values = ref<Record<string, string[]>>({})
const draft = ref<Dashboard>()
const shown = computed(() => draft.value ?? dashboard.value!)
// Every variable is sent: the server refuses a query with one it does not know.
const chosen = computed(() => Object.fromEntries(shown.value.content.variables.map(({ name }) => [name, values.value[name] ?? []])))

const edit = () => draft.value = JSON.parse(JSON.stringify(dashboard.value))
if (route.query.edit && isAdmin.value && !dashboard.value!.built_in) edit()

const isDirty = computed(() => !!draft.value && JSON.stringify(draft.value) !== JSON.stringify(dashboard.value))
const question = useOverlay().create(ConfirmModal, {
  props: { title: 'Leave without saving?', description: 'The changes to this dashboard are lost.', confirmLabel: 'Leave' }
})
const leave = async () => !isDirty.value || !!await question.open()
onBeforeRouteLeave(leave)
useEventListener(window, 'beforeunload', event => isDirty.value && event.preventDefault())
async function cancel() {
  if (await leave()) draft.value = undefined
}

const { pending, run } = useAction()
const save = () => run(async () => {
  const { name, description, content } = draft.value!
  await api(`/dashboards/${id}`, { method: 'PUT', body: { name, description, content } })
  await refresh()
  draft.value = undefined
}, 'Dashboard saved')
async function remove() {
  await api(`/dashboards/${id}`, { method: 'DELETE' })
  await navigateTo('/monitoring')
}
</script>

<template>
  <AppPage :title="dashboard!.name">
    <template #actions>
      <template v-if="draft">
        <UButton
          color="neutral"
          variant="ghost"
          icon="i-lucide-x"
          label="Cancel"
          @click="cancel"
        />
        <UButton
          icon="i-lucide-check"
          label="Save"
          :loading="pending"
          :disabled="!isDirty || !draft.name.trim()"
          @click="save"
        />
      </template>
      <ExportMenu
        v-else
        :url="`/dashboards/${id}/export`"
        :formats="[{ label: 'For Grafana (JSON)', value: 'grafana' }, { label: 'autodeploy.yaml', value: 'autodeploy' }]"
      />
      <template v-if="!draft && isAdmin">
        <DashboardForm :source="dashboard!" />
        <template v-if="!dashboard!.built_in">
          <ConfirmButton
            title="Delete dashboard"
            description="It disappears for everybody. The collected data stays."
            :action="remove"
          />
          <UButton
            icon="i-lucide-pencil"
            label="Edit"
            @click="edit"
          />
        </template>
      </template>
    </template>

    <TelemetryGate>
      <div
        v-if="draft"
        class="flex flex-wrap items-end gap-3"
      >
        <UFormField label="Name">
          <UInput
            v-model="draft.name"
            maxlength="64"
          />
        </UFormField>
        <UFormField
          label="Description"
          class="min-w-48 flex-1"
        >
          <UInput
            v-model="draft.description"
            maxlength="500"
            class="w-full"
          />
        </UFormField>
        <VariablesEditor v-model="draft.content.variables" />
        <UButton
          v-if="draft.content.panels.length < 50"
          icon="i-lucide-plus"
          label="Add panel"
          @click="draft.content.panels.push(newPanel())"
        />
      </div>
      <p
        v-else-if="dashboard!.description"
        class="text-sm text-muted"
      >
        {{ dashboard!.description }}
      </p>
      <div class="flex flex-wrap gap-2">
        <VariableInput
          v-for="variable in shown.content.variables"
          :key="`${!!draft}-${JSON.stringify(variable)}`"
          :model-value="values[variable.name] ?? []"
          :variable="variable"
          :dashboard-id="draft ? undefined : id"
          @update:model-value="values[variable.name] = $event"
        />
        <USelect
          v-model="hours"
          :items="ranges"
          aria-label="Time range"
          class="ms-auto w-40"
        />
      </div>
      <UEmpty
        v-if="!shown.content.panels.length"
        icon="i-lucide-chart-line"
        title="No panels yet"
        :description="draft ? 'Add the first one with Add panel.' : 'An administrator can add them with Edit.'"
      />
      <DashboardPanels
        v-else
        :key="String(!!draft)"
        :model-value="shown.content.panels"
        :dashboard-id="draft ? undefined : id"
        :variables="shown.content.variables"
        :hours="hours"
        :values="chosen"
        @update:model-value="draft && (draft.content.panels = $event)"
      />
    </TelemetryGate>
  </AppPage>
</template>
