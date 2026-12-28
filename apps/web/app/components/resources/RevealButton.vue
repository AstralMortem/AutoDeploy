<script setup lang="ts">
const props = defineProps<{ resourceId: string }>()
const open = ref(false)
const values = ref<Record<string, string>>({})
const { pending, run } = useAction()

const reveal = () => run(async () => {
  values.value = await api(`/resources/${props.resourceId}/reveal`, { method: 'POST' })
  open.value = true
})
watch(open, (isOpen) => {
  if (!isOpen) values.value = {}
})
</script>

<template>
  <UTooltip text="Show connection details">
    <UButton
      size="sm"
      color="neutral"
      variant="ghost"
      icon="i-lucide-eye"
      aria-label="Show connection details"
      :loading="pending"
      @click="reveal"
    />
  </UTooltip>
  <UModal
    v-model:open="open"
    title="Connection details"
    description="Hostnames work inside the environment's network. Linked applications get these automatically."
  >
    <template #body>
      <UFormField
        v-for="(value, name) in values"
        :key="name"
        :label="name"
        class="mb-3"
      >
        <CopyField :value="value" />
      </UFormField>
    </template>
  </UModal>
</template>
