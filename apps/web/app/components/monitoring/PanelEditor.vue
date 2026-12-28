<script setup lang="ts">
import { refDebounced } from '@vueuse/core'
import type { DashboardVariable, Panel } from '~/utils/types'

const props = defineProps<{ panel: Panel, variables: DashboardVariable[], hours: number, values: Record<string, string[]> }>()
const emit = defineEmits<{ save: [panel: Panel], close: [] }>()

const state = ref<Panel>(structuredClone(toRaw(props.panel)))
// A finished thought, not every key press, goes to the server.
const snapshot = computed(() => JSON.stringify(state.value))
const settled = refDebounced(snapshot, 600)
const preview = computed<Panel>(() => JSON.parse(settled.value))

const hasLimits = computed(() => state.value.kind === 'stat' || state.value.kind === 'table')
watch(() => state.value.kind, (kind) => {
  if (kind === 'logs') {
    state.value.source = 'loki'
    state.value.queries.splice(1)
  }
  if (kind !== 'text' && !state.value.queries.length) state.value.queries.push(newQuery())
})

const metrics = ref<string[]>([])
const { pending: loadingMetrics, run } = useAction()
const loadMetrics = (open: boolean) => open && !metrics.value.length && run(async () => {
  const variable = JSON.stringify({ name: 'metric', title: 'Metric', field: '__name__' })
  metrics.value = await api<string[]>('/dashboards/preview/values', { query: { variable } })
})

const hint = computed(() => {
  const names = props.variables.map(variable => `=~"$${variable.name}"`).join(', ')
  return `${state.value.source === 'loki' ? 'LogQL' : 'PromQL'}. ${names ? `Variables: ${names}. ` : ''}In rate() use [$__rate_interval].`
})
const labelHint = computed(() => state.value.kind === 'table' ? 'Column title' : 'For example {{service}}. Empty: all labels')

function setLimit(query: Panel['queries'][number], key: 'warn_at' | 'critical_at', value: unknown) {
  query[key] = typeof value === 'number' && Number.isFinite(value) ? value : null
}

function submit() {
  const { kind, queries } = state.value
  emit('save', { ...structuredClone(toRaw(state.value)), queries: kind === 'text' ? [] : queries.map(query => ({ ...query })) })
}
</script>

<template>
  <USlideover
    :open="true"
    title="Panel"
    description="Saved together with the dashboard."
    :ui="{ content: 'sm:max-w-3xl' }"
    @update:open="emit('close')"
  >
    <template #body>
      <AppForm
        id="panel"
        :schema="panelSchema(state.kind)"
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <PanelCard
          :panel="preview"
          :hours="hours"
          :values="values"
        />
        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField
            label="Title"
            name="title"
          >
            <UInput
              v-model="state.title"
              required
              class="w-full"
            />
          </UFormField>
          <UFormField label="Show as">
            <USelect
              v-model="state.kind"
              :items="panelKinds"
              class="w-full"
            />
          </UFormField>
          <UFormField label="Width">
            <USelect
              v-model="state.width"
              :items="panelWidths"
              class="w-full"
            />
          </UFormField>
          <UFormField label="Height">
            <USelect
              v-model="state.height"
              :items="panelHeights"
              class="w-full"
            />
          </UFormField>
        </div>
        <UFormField
          label="Description"
          name="description"
        >
          <UInput
            v-model="state.description"
            class="w-full"
          />
        </UFormField>
        <UFormField
          v-if="state.kind === 'text'"
          label="Text"
          name="text"
        >
          <UTextarea
            v-model="state.text"
            :rows="6"
            class="w-full"
          />
        </UFormField>
        <template v-else>
          <div class="grid gap-4 sm:grid-cols-2">
            <UFormField label="Data">
              <USelect
                v-model="state.source"
                :items="dataSources"
                :disabled="state.kind === 'logs'"
                class="w-full"
              />
            </UFormField>
            <UFormField
              v-if="state.source === 'prometheus'"
              label="Add a metric to the last query"
            >
              <USelectMenu
                :model-value="undefined"
                :items="metrics"
                :loading="loadingMetrics"
                virtualize
                placeholder="Find a metric"
                class="w-full"
                @update:open="loadMetrics"
                @update:model-value="state.queries.at(-1)!.expression += $event"
              />
            </UFormField>
          </div>
          <fieldset
            v-for="(query, index) in state.queries"
            :key="index"
            class="space-y-3 rounded-md border border-default p-4"
          >
            <legend class="px-1 text-sm font-medium">
              Query {{ index + 1 }}
            </legend>
            <UFormField
              label="Query"
              :name="`queries.${index}.expression`"
              :help="hint"
            >
              <UTextarea
                v-model="query.expression"
                required
                autoresize
                :rows="2"
                spellcheck="false"
                class="w-full"
                :ui="{ base: 'font-mono' }"
              />
            </UFormField>
            <div
              v-if="state.kind !== 'logs'"
              class="grid gap-3 sm:grid-cols-2"
            >
              <UFormField
                label="Name"
                :name="`queries.${index}.label`"
                :help="labelHint"
              >
                <UInput
                  v-model="query.label"
                  class="w-full"
                />
              </UFormField>
              <UFormField label="Unit">
                <USelect
                  v-model="query.unit"
                  :items="units"
                  class="w-full"
                />
              </UFormField>
              <template v-if="hasLimits && query.unit !== 'state'">
                <UFormField
                  label="Yellow from"
                  help="In the unit of the query"
                >
                  <UInput
                    :model-value="query.warn_at ?? undefined"
                    type="number"
                    step="any"
                    class="w-full"
                    @update:model-value="setLimit(query, 'warn_at', $event)"
                  />
                </UFormField>
                <UFormField
                  label="Red from"
                  help="Lower than yellow: low values are bad"
                >
                  <UInput
                    :model-value="query.critical_at ?? undefined"
                    type="number"
                    step="any"
                    class="w-full"
                    @update:model-value="setLimit(query, 'critical_at', $event)"
                  />
                </UFormField>
              </template>
            </div>
            <UButton
              v-if="state.queries.length > 1"
              color="error"
              variant="soft"
              size="sm"
              icon="i-lucide-trash-2"
              label="Remove query"
              @click="state.queries.splice(index, 1)"
            />
          </fieldset>
          <UButton
            v-if="state.kind !== 'logs' && state.queries.length < 12"
            color="neutral"
            variant="soft"
            icon="i-lucide-plus"
            label="Add query"
            @click="state.queries.push(newQuery())"
          />
        </template>
      </AppForm>
    </template>
    <template #footer>
      <UButton
        color="neutral"
        variant="ghost"
        label="Cancel"
        @click="emit('close')"
      />
      <UButton
        type="submit"
        form="panel"
        label="Apply"
      />
    </template>
  </USlideover>
</template>
