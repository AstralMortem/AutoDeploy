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
  <UEmpty
    v-else-if="!dashboards?.length"
    icon="i-lucide-chart-line"
    title="No dashboards for your projects"
    description="Dashboards in the autodeploy.yaml of a project appear here. The metrics and logs of an application are on its page."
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
