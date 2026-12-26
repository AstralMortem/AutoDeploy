<script setup lang="ts">
const props = defineProps<{ status: string }>()
const look = computed(() => statusLook(props.status))
</script>

<template>
  <UBadge
    :color="look.color"
    variant="subtle"
    :icon="look.icon"
    :label="look.label"
    :ui="{ leadingIcon: look.spin ? 'animate-spin' : '' }"
  />
</template>
