<script setup lang="ts">
import { refDebounced } from '@vueuse/core'
import type { AlertRule, Panel } from '~/utils/types'

const props = defineProps<{ rule?: AlertRule }>()
const emit = defineEmits<{ saved: [], close: [] }>()

const state = reactive({
  name: props.rule?.name ?? '',
  enabled: props.rule?.enabled ?? true,
  content: props.rule ? { ...props.rule.content } : newRuleContent()
})
const sides = [{ label: 'Above', value: true }, { label: 'Below', value: false }]

// A finished thought, not every key press, goes to the server.
const query = computed(() => JSON.stringify({ expression: state.content.expression, unit: state.content.unit, source: state.content.source }))
const settled = refDebounced(query, 600)
const preview = computed<Panel>(() => {
  const { source, ...rest } = JSON.parse(settled.value)
  return { ...newPanel(), title: 'Last 24 hours', source, queries: [{ ...newQuery(), ...rest }] }
})

const { pending, run } = useAction()
const submit = () => run(async () => {
  await api(props.rule ? `/alerts/rules/${props.rule.id}` : '/alerts/rules', { method: props.rule ? 'PUT' : 'POST', body: state })
  emit('saved')
  emit('close')
}, 'Rule saved')
</script>

<template>
  <USlideover
    :open="true"
    :title="rule ? 'Edit rule' : 'New rule'"
    description="Every series that the query returns is an alert of its own."
    :ui="{ content: 'sm:max-w-3xl' }"
    @update:open="emit('close')"
  >
    <template #body>
      <AppForm
        id="rule"
        :schema="ruleSchema"
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <PanelCard
          :panel="preview"
          :hours="24"
          :values="{}"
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
          label="Query"
          name="content.expression"
          :help="`${state.content.source === 'loki' ? 'LogQL that counts lines' : 'PromQL'}. Group it by the labels that tell alerts apart, for example sum by (service, env).`"
        >
          <UTextarea
            v-model="state.content.expression"
            required
            autoresize
            :rows="3"
            spellcheck="false"
            class="w-full"
            :ui="{ base: 'font-mono' }"
          />
        </UFormField>
        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Data">
            <USelect
              v-model="state.content.source"
              :items="dataSources"
              class="w-full"
            />
          </UFormField>
          <UFormField label="Unit">
            <USelect
              v-model="state.content.unit"
              :items="units"
              class="w-full"
            />
          </UFormField>
          <UFormField label="Alert when a value is">
            <USelect
              v-model="state.content.above"
              :items="sides"
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Limit"
            name="content.threshold"
            :help="state.content.unit === 'state' ? 'Up is 1 and down is 0: choose below 1' : 'In the unit of the query'"
          >
            <UInput
              v-model.number="state.content.threshold"
              type="number"
              step="any"
              required
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="For how many minutes"
            name="content.minutes"
            help="0: at once"
          >
            <UInputNumber
              v-model="state.content.minutes"
              :min="0"
              :max="1440"
              required
              class="w-full"
            />
          </UFormField>
          <UFormField label="Severity">
            <USelect
              v-model="state.content.severity"
              :items="severities"
              class="w-full"
            />
          </UFormField>
        </div>
        <UFormField
          label="What to do"
          name="content.description"
          help="Part of the message"
        >
          <UTextarea
            v-model="state.content.description"
            autoresize
            :rows="2"
            class="w-full"
          />
        </UFormField>
        <USwitch
          v-model="state.enabled"
          label="On"
        />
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
        form="rule"
        label="Save"
        :loading="pending"
      />
    </template>
  </USlideover>
</template>
