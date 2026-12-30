<script setup lang="ts">
import type { Blueprint, RepositoryRef } from '~/utils/types'

/** Pick a repository, see what its autodeploy.yaml describes, enter the secrets it needs. */
const props = defineProps<{ url: string }>()
const repository = defineModel<RepositoryRef>('repository', { required: true })
const secrets = defineModel<Record<string, string>>('secrets', { required: true })
const ready = defineModel<boolean>('ready', { required: true })

const { data: blueprint, status, error, execute, clear } = useLazyAsyncData(`blueprint:${props.url}`, () => api<Blueprint>(props.url, { query: repository.value }), { immediate: false })

watch(() => [repository.value.repository, repository.value.branch], ([name, branch]) => {
  clear()
  if (name && branch) execute()
}, { immediate: true })
// Empty ones have to exist, or the form does not know that they are missing.
watch(blueprint, value => secrets.value = Object.fromEntries((value?.secrets ?? []).map(name => [name, ''])), { immediate: true })
watch(() => status.value === 'success' && !!blueprint.value, value => ready.value = value, { immediate: true })
</script>

<template>
  <div class="space-y-4">
    <RepositoryFields v-model="repository" />
    <UAlert
      v-if="error"
      color="warning"
      variant="subtle"
      icon="i-lucide-file-warning"
      :title="error.statusCode === 404 ? 'No autodeploy.yaml' : 'This repository cannot be used yet'"
      :description="errorMessage(error)"
      :actions="[{ label: 'How to write the file', to: 'https://github.com/AstralMortem/AutoDeploy/blob/main/docs/autodeploy-yaml.md', target: '_blank' }]"
    />
    <USkeleton
      v-else-if="status === 'pending'"
      class="h-24"
    />
    <template v-else-if="blueprint">
      <BlueprintSummary :blueprint="blueprint" />
      <UFormField
        v-for="name in blueprint.secrets"
        :key="name"
        :label="name"
        :name="`secrets.${name}`"
        help="Every application that lists this secret gets this value."
      >
        <div class="flex gap-2">
          <UInput
            v-model="secrets[name]"
            type="password"
            autocomplete="off"
            required
            class="flex-1"
          />
          <UButton
            color="neutral"
            variant="soft"
            icon="i-lucide-sparkles"
            label="Generate"
            :aria-label="`Generate a random key for ${name}`"
            @click="secrets[name] = randomKey()"
          />
        </div>
      </UFormField>
    </template>
  </div>
</template>
