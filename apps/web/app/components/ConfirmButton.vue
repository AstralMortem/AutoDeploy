<script setup lang="ts">
/** Button that asks first. With `phrase`, the user has to type it. */
const props = defineProps<{
  title: string
  description: string
  label?: string
  icon?: string
  phrase?: string
  confirmLabel?: string
  action: () => Promise<unknown>
}>()

const open = ref(false)
const typed = ref('')
const { pending, run } = useAction()

async function confirm() {
  if (await run(props.action)) open.value = false
}
watch(open, () => typed.value = '')
</script>

<template>
  <UModal
    v-model:open="open"
    :title="title"
    :description="description"
  >
    <UTooltip
      :text="title"
      :disabled="!!label"
    >
      <UButton
        color="error"
        :variant="label ? 'soft' : 'ghost'"
        size="sm"
        :icon="icon ?? 'i-lucide-trash-2'"
        :label="label"
        :aria-label="label ?? title"
      />
    </UTooltip>
    <template
      v-if="phrase"
      #body
    >
      <UFormField :label="`Type ${phrase} to confirm`">
        <UInput
          v-model="typed"
          autofocus
          class="w-full"
        />
      </UFormField>
    </template>
    <template #footer>
      <UButton
        color="neutral"
        variant="ghost"
        label="Cancel"
        @click="open = false"
      />
      <UButton
        color="error"
        :label="confirmLabel ?? 'Delete'"
        :loading="pending"
        :disabled="!!phrase && typed !== phrase"
        @click="confirm"
      />
    </template>
  </UModal>
</template>
