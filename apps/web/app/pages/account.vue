<script setup lang="ts">
const state = reactive({ current: '', new: '' })
const { pending, run } = useAction()

async function submit() {
  if (await run(() => api('/auth/password', { method: 'POST', body: state }), 'Password changed, other sessions signed out')) {
    Object.assign(state, { current: '', new: '' })
  }
}
</script>

<template>
  <AppPage title="Account">
    <UCard class="max-w-lg">
      <AppForm
        :schema="passwordSchema"
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <UFormField
          label="Current password"
          name="current"
        >
          <UInput
            v-model="state.current"
            type="password"
            autocomplete="current-password"
            required
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="New password"
          name="new"
          help="At least 10 characters"
        >
          <UInput
            v-model="state.new"
            type="password"
            autocomplete="new-password"
            required
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          label="Change password"
          :loading="pending"
        />
      </AppForm>
    </UCard>
    <ApiTokenManager />
  </AppPage>
</template>
