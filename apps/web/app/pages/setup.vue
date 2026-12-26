<script setup lang="ts">
import type { User } from '~/utils/types'

definePageMeta({ layout: 'auth' })
useHead({ title: 'Setup' })

const user = useUser()
const token = useRoute().query.token
const state = reactive({
  token: typeof token === 'string' ? token : '',
  platform_name: 'AutoDeploy',
  email: '',
  password: ''
})
const { pending, run } = useAction()

async function submit() {
  await run(async () => {
    user.value = await api<User>('/setup', { method: 'POST', body: state })
    await navigateTo('/settings')
  })
}
</script>

<template>
  <UForm
    :state="state"
    class="space-y-4"
    @submit="submit"
  >
    <div>
      <h1 class="text-lg font-semibold text-highlighted">
        Create the administrator
      </h1>
      <p class="text-sm text-muted">
        The installer printed the setup token. It is also in <code>platform.env</code> on the server.
      </p>
    </div>
    <UFormField
      label="Setup token"
      name="token"
      required
    >
      <UInput
        v-model="state.token"
        required
        autocomplete="off"
        class="w-full"
      />
    </UFormField>
    <UFormField
      label="Platform name"
      name="platform_name"
      required
    >
      <UInput
        v-model="state.platform_name"
        required
        maxlength="64"
        class="w-full"
      />
    </UFormField>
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
        class="w-full"
      />
    </UFormField>
    <UFormField
      label="Password"
      name="password"
      help="At least 10 characters"
      required
    >
      <UInput
        v-model="state.password"
        type="password"
        autocomplete="new-password"
        required
        minlength="10"
        class="w-full"
      />
    </UFormField>
    <UButton
      type="submit"
      label="Create administrator"
      block
      :loading="pending"
    />
  </UForm>
</template>
