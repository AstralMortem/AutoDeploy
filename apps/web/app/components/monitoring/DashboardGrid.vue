<script setup lang="ts">
import type { DashboardSummary } from '~/utils/types'

const { data: dashboards, error } = await useApi<DashboardSummary[]>('/dashboards')
</script>

<template>
  <UAlert
    v-if="error"
    color="error"
    variant="subtle"
    :title="errorMessage(error)"
  />
  <UPageGrid v-else>
    <UPageCard
      v-for="dashboard in dashboards"
      :key="dashboard.id"
      :to="`/monitoring/${dashboard.id}`"
      icon="i-lucide-chart-line"
      :title="dashboard.name"
      :description="dashboard.description"
    >
      <template
        v-if="dashboard.built_in"
        #footer
      >
        <UBadge
          color="neutral"
          variant="subtle"
          label="Built in"
        />
      </template>
    </UPageCard>
  </UPageGrid>
</template>
