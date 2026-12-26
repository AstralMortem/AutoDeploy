<script setup lang="ts">
import { useClipboard } from '@vueuse/core'

defineProps<{ value: string }>()
const { copy, copied } = useClipboard({ legacy: true })
</script>

<template>
  <UInput
    :model-value="value"
    readonly
    class="w-full"
    :ui="{ base: 'font-mono', trailing: 'pe-1' }"
  >
    <template #trailing>
      <UButton
        color="neutral"
        variant="ghost"
        size="sm"
        :icon="copied ? 'i-lucide-check' : 'i-lucide-copy'"
        aria-label="Copy"
        @click="copy(value)"
      />
    </template>
  </UInput>
</template>
