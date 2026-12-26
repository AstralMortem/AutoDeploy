<script setup lang="ts">
import type { Blueprint } from '~/utils/types'

defineProps<{ blueprint: Blueprint }>()

function describe(app: Blueprint['applications'][number]) {
  return [
    app.image ?? 'built from the repository',
    app.port ? `port ${app.port}` : 'worker',
    app.services.length && `uses ${app.services.join(', ')}`,
    ...app.domains
  ].filter(Boolean).join(' · ')
}
</script>

<template>
  <ul class="space-y-2 rounded-md border border-default p-3 text-sm">
    <li
      v-for="(kind, name) in blueprint.services"
      :key="name"
      class="flex items-center gap-2"
    >
      <UIcon
        :name="resourceKinds[kind].icon"
        class="shrink-0"
      />
      <span class="font-medium text-highlighted">{{ name }}</span>
      <span class="text-muted">{{ resourceKinds[kind].label }}</span>
    </li>
    <li
      v-for="app in blueprint.applications"
      :key="app.name"
      class="flex items-center gap-2"
    >
      <UIcon
        name="i-lucide-box"
        class="shrink-0"
      />
      <span class="font-medium text-highlighted">{{ app.name }}</span>
      <span class="text-muted">{{ describe(app) }}</span>
    </li>
  </ul>
  <p
    v-if="blueprint.unmentioned.length"
    class="text-sm text-muted"
  >
    Not in the file, so left as they are: {{ blueprint.unmentioned.join(', ') }}
  </p>
</template>
