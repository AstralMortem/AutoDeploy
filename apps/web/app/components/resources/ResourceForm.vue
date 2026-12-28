<script setup lang="ts">
import type { ResourceKind, ServicesStatus } from '~/utils/types'

const props = defineProps<{ environmentId: string }>()
const emit = defineEmits<{ created: [] }>()

const { data: status } = await useApi<ServicesStatus | null>('/infrastructure/services')
const open = ref(false)
const state = reactive({ kind: 'postgres' as ResourceKind, name: '' })
const { pending, run } = useAction()

const items = computed(() => Object.entries(resourceKinds).map(([value, kind]) => {
  const installed = status.value?.services[value as ResourceKind]?.installed
  return { value, label: kind.label, icon: kind.icon, description: installed ? kind.description : 'Not installed on this server', disabled: !installed }
}))

async function submit() {
  if (await run(() => api(`/environments/${props.environmentId}/resources`, { method: 'POST', body: state }), 'Provisioning')) {
    open.value = false
    state.name = ''
    emit('created')
  }
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="Add a service"
    description="Provisioned on this server's shared instance, with its own credentials."
  >
    <UButton
      icon="i-lucide-plus"
      label="Add service"
      color="neutral"
      variant="soft"
    />
    <template #body>
      <UForm
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <URadioGroup
          v-model="state.kind"
          :items="items"
          variant="card"
          legend="Kind"
        />
        <UFormField
          label="Name"
          name="name"
        >
          <UInput
            v-model="state.name"
            placeholder="main-db"
            pattern="[a-z]([a-z0-9\-]{0,38}[a-z0-9])?"
            required
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          label="Create"
          :loading="pending"
        />
      </UForm>
    </template>
  </UModal>
</template>
