<script setup lang="ts">
import type { JobRun } from '~/utils/types'

/** The last runs of a job, and the output of one of them. */
const props = defineProps<{ appId: string, name: string, readonly?: boolean }>()
const emit = defineEmits<{ close: [] }>()

const { data: runs, refresh } = useApi<JobRun[]>(`/applications/${props.appId}/jobs/${props.name}/runs`)
const chosen = ref<string>()
const current = computed(() => runs.value?.find(run => run.id === chosen.value) ?? runs.value?.[0])
const output = ref('')
usePolling(refresh, 2_000)
watch(() => [current.value?.id, current.value?.in_progress], async () => {
  output.value = ''
  const id = current.value?.id
  if (!id || current.value?.in_progress) return
  const run = await api<{ output: string }>(`/job-runs/${id}`)
  if (id === current.value?.id) output.value = run.output
}, { immediate: true })

const items = computed(() => (runs.value ?? []).map(run => ({
  label: `${formatTime(run.created_at)}, ${run.created_by ?? 'schedule'}: ${run.status}`, value: run.id
})))
const lines = computed(() => output.value.split('\n').filter(Boolean).map((line) => {
  const space = line.indexOf(' ')
  return { prefix: new Date(line.slice(0, space)).toLocaleTimeString(), text: line.slice(space + 1) }
}))
const { pending, run: act } = useAction()
const cancel = () => act(async () => {
  await api(`/job-runs/${current.value!.id}/cancel`, { method: 'POST' })
  await refresh()
})
</script>

<template>
  <UModal
    :open="true"
    :title="`Runs of ${name}`"
    description="The last 20 are kept."
    :ui="{ content: 'max-w-3xl' }"
    @update:open="emit('close')"
  >
    <template #body>
      <UEmpty
        v-if="!current"
        icon="i-lucide-history"
        title="It has not run yet"
      />
      <div
        v-else
        class="space-y-4"
      >
        <div class="flex flex-wrap items-center gap-2">
          <USelect
            :model-value="current.id"
            :items="items"
            aria-label="Run"
            class="min-w-0 flex-1"
            @update:model-value="chosen = $event"
          />
          <StatusBadge :status="current.status" />
          <UButton
            v-if="current.in_progress && !readonly"
            color="error"
            variant="soft"
            label="Cancel"
            :loading="pending"
            @click="cancel"
          />
        </div>
        <UAlert
          v-if="current.error"
          color="error"
          variant="subtle"
          :title="current.error"
        />
        <LogView
          :lines="lines"
          :height="320"
          :empty="current.in_progress ? 'The output appears when it ends' : 'It did not write anything'"
        />
      </div>
    </template>
  </UModal>
</template>
