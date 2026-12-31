<script setup lang="ts">
import type { User } from '~/utils/types'

definePageMeta({ layout: 'auth' })
useHead({ title: 'Sign in' })

const user = useUser()
const state = reactive({ email: '', password: '' })
const { pending, run } = useAction()

async function submit() {
  await run(async () => {
    user.value = await api<User>('/auth/login', { method: 'POST', body: state })
    // Somebody who came through a "Deploy to AutoDeploy" button goes on to it.
    const { query } = useRoute()
    await navigateTo(query.repository ? { path: '/projects', query } : '/')
  })
}
</script>

<template>
  <AppForm
    :schema="loginSchema"
    :state="state"
    class="space-y-4"
    @submit="submit"
  >
    <h1 class="text-lg font-semibold text-highlighted">
      Sign in
    </h1>
    <UFormField
      label="Email"
      name="email"
      required
    >
      <UInput
        v-model="state.email"
        type="email"
        autocomplete="username"
        required
        autofocus
        class="w-full"
      />
    </UFormField>
    <UFormField
      label="Password"
      name="password"
      required
    >
      <UInput
        v-model="state.password"
        type="password"
        autocomplete="current-password"
        required
        class="w-full"
      />
    </UFormField>
    <UButton
      type="submit"
      label="Sign in"
      block
      :loading="pending"
    />
  </AppForm>
</template>
