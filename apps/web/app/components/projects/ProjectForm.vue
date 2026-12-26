<script setup lang="ts">
import type { Project } from '~/utils/types'

const open = ref(false)
const state = reactive({ name: '', description: '' })
const { pending, run } = useAction()

function submit() {
  return run(async () => {
    const project = await api<Project>('/projects', { method: 'POST', body: state })
    await navigateTo(`/projects/${project.id}`)
  })
}
</script>

<template>
  <UModal
    v-model:open="open"
    title="New project"
    description="Starts with a production environment."
  >
    <UButton
      icon="i-lucide-plus"
      label="New project"
    />
    <template #body>
      <UForm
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
            maxlength="64"
            autofocus
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Description"
          name="description"
        >
          <UInput
            v-model="state.description"
            maxlength="500"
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
