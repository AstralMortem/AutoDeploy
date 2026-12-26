<script setup lang="ts">
import type { ServicesStatus } from '~/utils/types'

const { data: status, refresh } = await useApi<ServicesStatus | null>('/infrastructure/services')
usePolling(refresh, 20_000)

const state = (service: ServicesStatus['services']['redis']) =>
  !service.installed ? { label: 'Not installed', color: 'neutral' as const } : service.healthy ? { label: 'Healthy', color: 'success' as const } : { label: 'Unavailable', color: 'error' as const }
</script>

<template>
  <div class="grid gap-4 md:grid-cols-3">
    <UCard
      v-for="(service, kind) in status?.services"
      :key="kind"
    >
      <div class="flex items-center gap-2">
        <UIcon
          :name="resourceKinds[kind].icon"
          class="size-5"
        />
        <span class="font-medium text-highlighted">{{ resourceKinds[kind].label }}</span>
        <UBadge
          class="ms-auto"
          variant="subtle"
          v-bind="state(service)"
        />
      </div>
      <p
        v-if="service.error"
        class="mt-2 text-xs text-muted"
      >
        {{ service.error }}
      </p>
    </UCard>
  </div>
</template>
