<script setup lang="ts">
import type { Project } from '~/utils/types'

const { data: projects, refresh } = await useApi<Project[]>('/projects')
usePolling(refresh, 15_000)

const apps = (project: Project) => project.environments.flatMap(environment => environment.applications)
const problems = (project: Project) => apps(project).filter(app => app.runtime_status === 'crashing').length
</script>

<template>
  <UEmpty
    v-if="!projects?.length"
    icon="i-lucide-folder-plus"
    title="No projects yet"
    description="A project groups applications and the services they share, split into environments."
  />
  <div
    v-else
    class="grid gap-4 md:grid-cols-2 xl:grid-cols-3"
  >
    <UPageCard
      v-for="project in projects"
      :key="project.id"
      :to="`/projects/${project.id}`"
      :title="project.name"
      :description="project.description"
      variant="outline"
    >
      <div class="flex flex-wrap gap-2 text-sm text-muted">
        <span>{{ formatCount(project.environments.length, 'environment') }}</span>
        <span>·</span>
        <span>{{ formatCount(apps(project).length, 'application') }}</span>
        <UBadge
          v-if="problems(project)"
          color="error"
          variant="subtle"
          :label="`${problems(project)} crashing`"
        />
      </div>
    </UPageCard>
  </div>
</template>
