<script setup lang="ts">
import type { NuxtError } from '#app'

defineProps<{ error: NuxtError }>()
useHead({ title: 'Error' })
</script>

<template>
  <UApp>
    <UError
      :error="error"
      redirect="/"
      :clear="{ label: 'Back to the overview' }"
    />
  </UApp>
</template>
