<script setup lang="ts">
import type { Dashboard } from '~/utils/types'

/** Creates an empty dashboard, or a copy of `source`. */
const props = defineProps<{ source?: Dashboard }>()
const open = ref(false)
const state = reactive({ name: '', description: '' })
watch(open, (isOpen) => {
  if (isOpen && props.source) Object.assign(state, { name: `${props.source.name} copy`, description: props.source.description })
})
const { pending, run } = useAction()

const submit = () => run(async () => {
  const body = { ...state, content: props.source?.content }
  const created = await api<Dashboard>('/dashboards', { method: 'POST', body })
  await navigateTo({ path: `/monitoring/${created.id}`, query: { edit: 'true' } })
})
</script>

<template>
  <UModal
    v-model:open="open"
    :title="source ? 'Duplicate dashboard' : 'New dashboard'"
    :description="source ? 'The copy is yours to change.' : 'Starts empty. Everybody who can sign in can see it.'"
  >
    <UButton
      :icon="source ? 'i-lucide-copy' : 'i-lucide-plus'"
      :label="source ? 'Duplicate' : 'New dashboard'"
      :color="source ? 'neutral' : 'primary'"
      :variant="source ? 'soft' : 'solid'"
    />
    <template #body>
      <AppForm
        :schema="dashboardSchema"
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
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
          label="Description"
          name="description"
        >
          <UInput
            v-model="state.description"
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          label="Create"
          :loading="pending"
        />
      </AppForm>
    </template>
  </UModal>
</template>
