<script setup lang="ts">
/** Opened with useOverlay. Its result is true only when the user confirms. */
defineProps<{ title: string, description: string, confirmLabel: string }>()
const emit = defineEmits<{ close: [confirmed: boolean] }>()
</script>

<template>
  <UModal
    :title="title"
    :description="description"
  >
    <template #footer>
      <UButton
        color="neutral"
        variant="ghost"
        label="Cancel"
        @click="emit('close', false)"
      />
      <UButton
        color="error"
        :label="confirmLabel"
        @click="emit('close', true)"
      />
    </template>
  </UModal>
</template>
