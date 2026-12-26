<script setup lang="ts">
import { refDebounced } from '@vueuse/core'
import type { DashboardVariable } from '~/utils/types'

/** With `dashboardId` it reads the saved variable, without it the one given here. */
const props = defineProps<{ variable: DashboardVariable, dashboardId?: string }>()
const selected = defineModel<string[]>({ required: true })

const text = ref(selected.value[0] ?? '')
const search = refDebounced(text, 500)
watch(search, value => selected.value = value ? [value] : [])

const { data: options, error, status } = useApi<string[]>(
  () => props.dashboardId ? `/dashboards/${props.dashboardId}/variables/${props.variable.name}` : '/dashboards/preview/values',
  {
    lazy: true,
    immediate: props.variable.kind === 'label',
    query: computed(() => props.dashboardId ? {} : { variable: JSON.stringify(props.variable) })
  }
)
</script>

<template>
  <UInput
    v-if="variable.kind === 'text'"
    v-model="text"
    icon="i-lucide-search"
    :placeholder="variable.title"
    :aria-label="variable.title"
    class="w-56"
  />
  <USelectMenu
    v-else
    v-model="selected"
    multiple
    :items="options ?? []"
    :loading="status === 'pending'"
    :placeholder="error ? `${variable.title}: ${errorMessage(error)}` : `${variable.title}: all`"
    :aria-label="variable.title"
    class="w-56"
  />
</template>
