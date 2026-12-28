<script setup lang="ts">
import type { Application } from '~/utils/types'

const environment = useRoute().query.environment as string
const name = ref('')
const config = ref(defaultAppConfig())
const { pending, run } = useAction()

function submit() {
  return run(async () => {
    const app = await api<Application>(`/environments/${environment}/applications`, {
      method: 'POST',
      body: { name: name.value, ...toAppConfig(config.value) }
    })
    await navigateTo(`/applications/${app.id}`)
  })
}
</script>

<template>
  <AppPage title="New application">
    <UCard class="max-w-3xl">
      <AppForm
        :schema="newAppSchema(config)"
        :state="{ ...config, name }"
        class="space-y-4"
        @submit="submit"
      >
        <UFormField
          label="Name"
          name="name"
          help="Lowercase letters, digits and dashes. Other applications in the environment reach it at this hostname."
        >
          <UInput
            v-model="name"
            required
            autofocus
            class="w-full"
          />
        </UFormField>
        <AppConfigFields v-model="config" />
        <UButton
          type="submit"
          label="Create application"
          :loading="pending"
        />
      </AppForm>
    </UCard>
  </AppPage>
</template>
