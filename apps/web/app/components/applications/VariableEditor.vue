<script setup lang="ts">
import type { Variable } from '~/utils/types'

const props = defineProps<{ appId: string }>()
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
  <form
    class="max-w-4xl space-y-3"
    @submit.prevent="save"
  >
    <p class="text-sm text-muted">
      Changes apply on the next deployment. Secret values are write-only.
    </p>
    <UEmpty
      v-if="!rows.length"
      icon="i-lucide-key-round"
      title="No variables"
      description="Add them one by one or import a .env file."
    />
    <div
      v-for="(row, index) in rows"
      :key="index"
      class="flex flex-wrap items-center gap-2"
    >
      <UInput
        v-model="row.name"
        placeholder="NAME"
        aria-label="Variable name"
        pattern="[A-Za-z_][A-Za-z0-9_]*"
        required
        class="w-64 font-mono"
      />
      <UInput
        v-model="row.value as string"
        :type="row.is_secret ? 'password' : 'text'"
        :placeholder="row.stored ? 'Stored. Type to replace' : 'value'"
        :aria-label="`Value of ${row.name || 'new variable'}`"
        autocomplete="off"
        class="min-w-48 flex-1 font-mono"
      />
      <USwitch
        v-model="row.is_secret"
        label="Secret"
      />
      <USwitch
        v-model="row.is_build"
        label="Build"
        title="Also available while building: as a build argument, or as a secret mount if secret"
      />
      <UButton
        color="neutral"
        variant="ghost"
        icon="i-lucide-x"
        :aria-label="`Remove ${row.name || 'variable'}`"
        @click="rows.splice(index, 1)"
      />
    </div>
    <div class="flex gap-2">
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
  </form>
</template>
