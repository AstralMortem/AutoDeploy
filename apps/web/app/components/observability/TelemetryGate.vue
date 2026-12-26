<script setup lang="ts">
import type { ObservabilityStatus } from '~/utils/types'

const { data: status } = await useApi<ObservabilityStatus>('/observability', { key: 'observability' })
</script>

<template>
  <slot v-if="status?.enabled" />
  <UEmpty
    v-else
    icon="i-lucide-activity"
    title="Observability is not installed"
    description="Set OBSERVABILITY=true in platform.env and run install.sh again to get metrics, traces and log history."
  />
</template>
