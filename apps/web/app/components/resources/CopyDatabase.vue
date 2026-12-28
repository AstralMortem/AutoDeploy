<script setup lang="ts">
import type { Resource } from '~/utils/types'

const props = defineProps<{ resource: Resource }>()
const open = ref(false)
const state = reactive({ url: '', phrase: '' })
const { pending, run } = useAction()
const scheme = computed(() => resourceKinds[props.resource.kind].schemes[0])

const example = computed(() => `${scheme.value}://user:password@server/name`)
const schema = computed(() => copySchema(props.resource.kind, example.value))

async function submit() {
  const copy = () => api(`/resources/${props.resource.id}/copy`, { method: 'POST', body: { url: state.url } })
  if (await run(copy, 'Copying. An event tells when it is done')) open.value = false
}
watch(open, () => Object.assign(state, { url: '', phrase: '' }))
</script>

<template>
  <UModal
    v-model:open="open"
    :title="`Copy data into ${resource.name}`"
    description="From a database on another server. Applications that use this service stop while the data is loaded."
  >
    <UTooltip text="Copy data from another server">
      <UButton
        color="neutral"
        variant="ghost"
        size="sm"
        icon="i-lucide-database-backup"
        aria-label="Copy data from another server"
      />
    </UTooltip>
    <template #body>
      <AppForm
        :schema="schema"
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <UFormField
          label="Address of the other database"
          name="url"
          help="This server must be able to reach it"
        >
          <UInput
            v-model="state.url"
            :placeholder="example"
            autocomplete="off"
            required
            class="w-full"
          />
        </UFormField>
        <UAlert
          color="warning"
          variant="subtle"
          icon="i-lucide-triangle-alert"
          title="Everything in this database is replaced"
        />
        <UFormField :label="`Type ${resource.name} to confirm`">
          <UInput
            v-model="state.phrase"
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          color="error"
          label="Replace the data"
          :loading="pending"
          :disabled="state.phrase !== resource.name"
        />
      </AppForm>
    </template>
  </UModal>
</template>
