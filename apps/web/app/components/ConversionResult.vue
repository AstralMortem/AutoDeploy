<script setup lang="ts">
import { useClipboard } from '@vueuse/core'

/** What a converter could not translate, and the autodeploy.yaml it made. */
const props = defineProps<{ notes: string[], yaml: string }>()
const { copy, copied } = useClipboard({ legacy: true })

function download() {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([props.yaml], { type: 'text/yaml' }))
  link.download = 'autodeploy.yaml'
  link.click()
  URL.revokeObjectURL(link.href)
}
</script>

<template>
  <div class="space-y-4">
    <UAlert
      v-if="notes.length"
      color="warning"
      variant="subtle"
      icon="i-lucide-triangle-alert"
      title="Check these"
    >
      <template #description>
        <ul class="max-h-48 list-disc space-y-1 overflow-auto ps-4">
          <li
            v-for="note in notes"
            :key="note"
          >
            {{ note }}
          </li>
        </ul>
      </template>
    </UAlert>
    <UFormField
      v-if="yaml"
      label="autodeploy.yaml"
    >
      <template #hint>
        <UButton
          color="neutral"
          variant="ghost"
          size="xs"
          :icon="copied ? 'i-lucide-check' : 'i-lucide-copy'"
          label="Copy"
          @click="copy(yaml)"
        />
        <UButton
          color="neutral"
          variant="ghost"
          size="xs"
          icon="i-lucide-download"
          label="Download"
          @click="download"
        />
      </template>
      <UTextarea
        :model-value="yaml"
        readonly
        :rows="10"
        class="w-full"
        :ui="{ base: 'font-mono text-xs' }"
      />
    </UFormField>
  </div>
</template>
