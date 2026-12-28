<script setup lang="ts">
import type { DashboardVariable } from '~/utils/types'

const variables = defineModel<DashboardVariable[]>({ required: true })
const kinds = [{ label: 'Values of a label', value: 'label' }, { label: 'Free text', value: 'text' }]
const open = ref(false)
const state = ref<DashboardVariable[]>([])
watch(open, isOpen => isOpen && (state.value = variables.value.map(variable => ({ ...variable }))))

function submit() {
  variables.value = state.value.map(variable => ({ ...variable }))
  open.value = false
}
</script>

<template>
  <USlideover
    v-model:open="open"
    title="Variables"
    description="Filters above the dashboard. Queries use them inside a regular expression, such as env=~&quot;$env&quot;."
    :ui="{ content: 'sm:max-w-xl' }"
  >
    <UButton
      color="neutral"
      variant="soft"
      icon="i-lucide-sliders-horizontal"
      label="Variables"
    />
    <template #body>
      <AppForm
        id="variables"
        :schema="dashboardVariablesSchema"
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <fieldset
          v-for="(variable, index) in state"
          :key="index"
          class="grid gap-3 rounded-md border border-default p-4 sm:grid-cols-2"
        >
          <legend class="px-1 text-sm font-medium">
            Variable {{ index + 1 }}
          </legend>
          <UFormField
            label="Name"
            :name="`${index}.name`"
            help="Used in queries as $name"
          >
            <UInput
              v-model="variable.name"
              required
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Title"
            :name="`${index}.title`"
          >
            <UInput
              v-model="variable.title"
              required
              class="w-full"
            />
          </UFormField>
          <UFormField label="Kind">
            <USelect
              v-model="variable.kind"
              :items="kinds"
              class="w-full"
            />
          </UFormField>
          <template v-if="variable.kind === 'label'">
            <UFormField label="Data">
              <USelect
                v-model="variable.source"
                :items="dataSources"
                class="w-full"
              />
            </UFormField>
            <UFormField
              label="Label"
              :name="`${index}.field`"
              help="Such as env, service or project"
            >
              <UInput
                v-model="variable.field"
                required
                class="w-full"
              />
            </UFormField>
            <UFormField
              label="Only from"
              :name="`${index}.selector`"
              help="A selector. Empty: everything"
            >
              <UInput
                v-model="variable.selector"
                class="w-full"
                :ui="{ base: 'font-mono' }"
              />
            </UFormField>
          </template>
          <UButton
            color="error"
            variant="soft"
            size="sm"
            icon="i-lucide-trash-2"
            label="Remove"
            class="justify-self-start"
            @click="state.splice(index, 1)"
          />
        </fieldset>
        <UButton
          v-if="state.length < 10"
          color="neutral"
          variant="soft"
          icon="i-lucide-plus"
          label="Add variable"
          @click="state.push(newVariable())"
        />
      </AppForm>
    </template>
    <template #footer>
      <UButton
        type="submit"
        form="variables"
        label="Apply"
      />
    </template>
  </USlideover>
</template>
