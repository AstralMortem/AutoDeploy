<script setup lang="ts">
import type { Project } from '~/utils/types'

const { data: projects } = await useApi<Project[]>('/projects')
const environment = ref('all')
const places = computed(() => [
  { label: 'All projects', value: 'all' },
  ...(projects.value ?? []).flatMap(project => project.environments.map(item => ({ label: `${project.name} / ${item.name}`, value: item.id })))
])
</script>

<template>
  <AppPage title="Errors">
    <IssueTable :environment-id="environment === 'all' ? undefined : environment">
      <template #filters>
        <USelectMenu
          v-model="environment"
          :items="places"
          value-key="value"
          aria-label="Environment"
          class="w-64"
        />
      </template>
    </IssueTable>
  </AppPage>
</template>
