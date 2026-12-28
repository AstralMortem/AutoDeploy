<script setup lang="ts">
import type { Application, Resource, ResourceLink } from '~/utils/types'

const props = defineProps<{ app: Application, readonly?: boolean }>()
const url = `/applications/${props.app.id}/links`
const { data: links, refresh } = await useApi<ResourceLink[]>(url)
const { data: resources } = await useApi<Resource[]>('/resources', { query: { environment_id: props.app.environment.id } })

const linkOf = (resource: Resource) => links.value?.find(link => link.resource_id === resource.id)
const schemes = reactive<Record<string, string>>({})
const { pending, run } = useAction()

async function toggle(resource: Resource, on: boolean) {
  const link = linkOf(resource)
  await run(() => on
    ? api(url, { method: 'POST', body: { resource_id: resource.id, scheme: schemes[resource.id] } })
    : api(`/links/${link!.id}`, { method: 'DELETE' }), 'Saved. Deploy to apply')
  await refresh()
}
</script>

<template>
  <div class="max-w-3xl space-y-3">
    <p class="text-sm text-muted">
      Attached services inject their connection variables on the next deployment.
    </p>
    <UEmpty
      v-if="!resources?.length"
      icon="i-lucide-database"
      title="No services in this environment"
      :actions="[{ label: 'Add one in the project', to: `/projects/${app.environment.project.id}?environment=${app.environment.id}` }]"
    />
    <UCard
      v-for="resource in resources"
      :key="resource.id"
      :ui="{ body: 'flex flex-wrap items-center gap-3' }"
    >
      <USwitch
        :model-value="!!linkOf(resource)"
        :disabled="pending || readonly"
        :label="resource.name"
        :description="resourceKinds[resource.kind].label"
        @update:model-value="toggle(resource, $event)"
      />
      <div class="ms-auto flex flex-wrap gap-2">
        <template v-if="linkOf(resource)">
          <UBadge
            v-for="name in linkOf(resource)!.variables"
            :key="name"
            color="neutral"
            variant="subtle"
            class="font-mono"
            :label="name"
          />
        </template>
        <USelect
          v-else-if="!readonly && resourceKinds[resource.kind].schemes.length > 1"
          v-model="schemes[resource.id]"
          :items="resourceKinds[resource.kind].schemes"
          :placeholder="`${resourceKinds[resource.kind].schemes[0]}://`"
          aria-label="URL scheme"
          class="w-52"
        />
      </div>
    </UCard>
  </div>
</template>
