<script setup lang="ts">
import type { FormErrorEvent } from '@nuxt/ui'
import type { ZodType } from 'zod'

/** UForm checked by a schema instead of by the browser, whose own messages would come first. */
defineProps<{ schema: ZodType, state: object }>()
const toast = useToast()
const attrs = useAttrs()
const id = attrs.id as string ?? useId()

// UForm enables its fields again only after this event, and a disabled one cannot take the focus.
const showError = ({ errors }: FormErrorEvent) => setTimeout(() => {
  const field = document.getElementById(String(id))?.querySelector<HTMLElement>('[aria-invalid=true]')
  if (field) field.focus()
  // The wrong field is not on the page, such as the repository while none is available.
  else toast.add({ title: errors[0]!.message, color: 'error', icon: 'i-lucide-circle-alert' })
})
</script>

<template>
  <UForm
    :id="id"
    novalidate
    :schema="schema"
    :state="state"
    @error="showError"
  >
    <slot />
  </UForm>
</template>
