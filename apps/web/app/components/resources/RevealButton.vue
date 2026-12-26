<script setup lang="ts">
import { useClipboard } from '@vueuse/core'

const props = defineProps<{ resourceId: string }>()
const open = ref(false)
const values = ref<Record<string, string>>({})
const { pending, run } = useAction()
const { copy, copied } = useClipboard()

const reveal = () => run(async () => {
  values.value = await api(`/resources/${props.resourceId}/reveal`, { method: 'POST' })
  open.value = true
})
watch(open, (isOpen) => {
  if (!isOpen) values.value = {}
})
</script>

<template>
  <UButton
    size="sm"
    color="neutral"
    variant="ghost"
    icon="i-lucide-eye"
    aria-label="Show connection details"
    :loading="pending"
    @click="reveal"
  />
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
        <UInput
          :model-value="value"
          readonly
          class="w-full font-mono"
        >
          <template #trailing>
            <UButton
              size="xs"
              color="neutral"
              variant="link"
              :icon="copied ? 'i-lucide-check' : 'i-lucide-copy'"
              :aria-label="`Copy ${name}`"
              @click="copy(value)"
            />
          </template>
        </UInput>
      </UFormField>
    </template>
  </UModal>
</template>
