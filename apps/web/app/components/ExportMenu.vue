<script setup lang="ts">
/** Downloads `url` in one of its formats. */
const props = defineProps<{ url: string, formats: { label: string, value: string }[] }>()
const items = computed(() => props.formats.map(({ label, value }) => ({
  label,
  to: `/api/v1${props.url}?format=${value}`,
  external: true,
  target: '_blank'
})))
</script>

<template>
  <UDropdownMenu :items="items">
    <UButton
      color="neutral"
      variant="soft"
      icon="i-lucide-download"
      label="Export"
    />
  </UDropdownMenu>
</template>
