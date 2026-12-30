<script setup lang="ts">
import type { Variable } from '~/utils/types'

const props = defineProps<{ appId: string, readonly?: boolean }>()
const url = `/applications/${props.appId}/variables`
const { data, refresh } = await useApi<Variable[]>(url)

// `stored`: a secret the server has; an empty input then means "keep it".
const rows = ref<(Variable & { stored: boolean })[]>([])
watch(data, (variables) => {
  rows.value = (variables ?? []).map(item => ({ ...item, stored: item.is_secret }))
}, { immediate: true })

const { pending, run } = useAction()
const importing = ref(false)
const importText = ref('')
const importSecret = ref(true)

// Not crypto.randomUUID: it is missing when the panel is opened over plain HTTP.
function randomKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(32)), byte => byte.toString(16).padStart(2, '0')).join('')
}

async function save() {
  const body = rows.value.map(({ name, value, is_secret, is_build, stored }) => ({ name, is_secret, is_build, value: value || (stored ? null : '') }))
  if (await run(() => api(url, { method: 'PUT', body }), 'Saved. Deploy to apply')) await refresh()
}

async function importEnv() {
  const body = { text: importText.value, is_secret: importSecret.value }
  if (await run(() => api(`${url}/import`, { method: 'POST', body }), 'Imported. Deploy to apply')) {
    importing.value = false
    importText.value = ''
    await refresh()
  }
}
</script>

<template>
  <AppForm
    :schema="variablesSchema"
    :state="rows"
    class="max-w-4xl space-y-3"
    @submit="save"
  >
    <p class="text-sm text-muted">
      Changes apply on the next deployment. Secret values are write-only.
    </p>
    <UEmpty
      v-if="!rows.length"
      icon="i-lucide-key-round"
      title="No variables"
      :description="readonly ? undefined : 'Add them one by one or import a .env file.'"
    />
    <fieldset
      v-for="(row, index) in rows"
      :key="index"
      :disabled="readonly"
      class="flex flex-wrap items-start gap-2 max-sm:pb-3"
    >
      <UFormField
        :name="`${index}.name`"
        class="w-full sm:w-64"
      >
        <UInput
          v-model="row.name"
          placeholder="NAME"
          aria-label="Variable name"
          required
          class="w-full font-mono"
        />
      </UFormField>
      <UInput
        v-model="row.value as string"
        :type="row.is_secret ? 'password' : 'text'"
        :placeholder="row.stored ? 'Stored. Type to replace' : 'value'"
        :aria-label="`Value of ${row.name || 'new variable'}`"
        autocomplete="off"
        class="w-full font-mono sm:w-auto sm:min-w-48 sm:flex-1"
      />
      <USwitch
        v-model="row.is_secret"
        label="Secret"
        class="h-8 items-center"
      />
      <USwitch
        v-model="row.is_build"
        label="Build"
        class="h-8 items-center"
        title="Also available while building: as a build argument, or as a secret mount if secret"
      />
      <UButton
        v-if="!readonly"
        color="neutral"
        variant="ghost"
        icon="i-lucide-sparkles"
        title="Generate a random key"
        :aria-label="`Generate a random key for ${row.name || 'new variable'}`"
        @click="row.value = randomKey()"
      />
      <UButton
        v-if="!readonly"
        color="neutral"
        variant="ghost"
        icon="i-lucide-x"
        :aria-label="`Remove ${row.name || 'variable'}`"
        @click="rows.splice(index, 1)"
      />
    </fieldset>
    <div
      v-if="!readonly"
      class="flex flex-wrap gap-2"
    >
      <UButton
        color="neutral"
        variant="soft"
        icon="i-lucide-plus"
        label="Add variable"
        @click="rows.push({ name: '', value: '', is_secret: true, is_build: false, stored: false })"
      />
      <UModal
        v-model:open="importing"
        title="Import .env"
        description="Adds or overwrites; other variables stay."
      >
        <UButton
          color="neutral"
          variant="soft"
          icon="i-lucide-file-up"
          label="Import .env"
        />
        <template #body>
          <div class="space-y-3">
            <UTextarea
              v-model="importText"
              :rows="10"
              placeholder="NAME=value"
              aria-label="Contents of the .env file"
              class="w-full font-mono"
            />
            <USwitch
              v-model="importSecret"
              label="Treat all as secrets"
            />
          </div>
        </template>
        <template #footer>
          <UButton
            label="Import"
            :loading="pending"
            @click="importEnv"
          />
        </template>
      </UModal>
      <UButton
        type="submit"
        label="Save"
        class="ms-auto"
        :loading="pending"
      />
    </div>
  </AppForm>
</template>
