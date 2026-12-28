<script setup lang="ts">
import type { AppJob, Application, JobStatus } from '~/utils/types'

const props = defineProps<{ app: Application, readonly?: boolean }>()
const url = `/applications/${props.app.id}`
const { data: jobs, refresh } = await useApi<JobStatus[]>(`${url}/jobs`)
usePolling(refresh, 5_000)

const { pending, run } = useAction()
const edited = ref<JobStatus | 'new'>()
const opened = ref<string>()

const columns = [
  { accessorKey: 'name', header: 'Job' },
  { accessorKey: 'schedule', header: 'Schedule' },
  { id: 'last', header: 'Last run' },
  { id: 'actions' }
]
const plain = ({ name, command, schedule, timeout_minutes }: AppJob): AppJob => ({ name, command, schedule, timeout_minutes })
const put = async (changed: AppJob[]) => {
  await api(url, { method: 'PATCH', body: { jobs: changed } })
  await refresh()
}
async function save(job: AppJob) {
  const old = edited.value === 'new' ? undefined : edited.value
  const others = (jobs.value ?? []).filter(item => item.name !== old?.name).map(plain)
  if (await run(() => put([...others, job]), 'Saved')) edited.value = undefined
}
const remove = (name: string) => put((jobs.value ?? []).filter(item => item.name !== name).map(plain))
const start = (name: string) => run(async () => {
  await api(`${url}/jobs/${name}/runs`, { method: 'POST' })
  await refresh()
  opened.value = name
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="text-sm text-muted">
        Commands that run next to the application, in the same image and with the same variables and volumes.
      </p>
      <UButton
        v-if="!readonly"
        icon="i-lucide-plus"
        label="New job"
        @click="edited = 'new'"
      />
    </div>
    <UTable
      :data="jobs ?? []"
      :columns="columns"
      empty="No jobs yet"
    >
      <template #name-cell="{ row }">
        <p class="font-medium text-highlighted">
          {{ row.original.name }}
        </p>
        <code class="block max-w-md truncate text-xs text-muted">{{ row.original.command }}</code>
      </template>
      <template #schedule-cell="{ row }">
        <template v-if="row.original.schedule">
          <code>{{ row.original.schedule }}</code>
          <p class="text-xs text-muted">
            {{ row.original.next_run ? `Next: ${formatTime(row.original.next_run)}` : 'Does not run here' }}
          </p>
        </template>
        <span
          v-else
          class="text-muted"
        >By hand</span>
      </template>
      <template #last-cell="{ row }">
        <template v-if="row.original.last_run">
          <StatusBadge :status="row.original.last_run.status" />
          <p class="text-xs text-muted">
            {{ formatTime(row.original.last_run.created_at) }}
          </p>
        </template>
        <span
          v-else
          class="text-muted"
        >Never</span>
      </template>
      <template #actions-cell="{ row }">
        <div class="flex justify-end gap-2">
          <UButton
            v-if="!readonly"
            color="neutral"
            variant="soft"
            size="sm"
            icon="i-lucide-play"
            label="Run now"
            :disabled="pending || row.original.last_run?.in_progress"
            @click="start(row.original.name)"
          />
          <UButton
            color="neutral"
            variant="ghost"
            size="sm"
            icon="i-lucide-history"
            :aria-label="`Runs of ${row.original.name}`"
            @click="opened = row.original.name"
          />
          <template v-if="!readonly">
            <UButton
              color="neutral"
              variant="ghost"
              size="sm"
              icon="i-lucide-pencil"
              :aria-label="`Edit ${row.original.name}`"
              @click="edited = row.original"
            />
            <ConfirmButton
              title="Delete job"
              :description="`${row.original.name} does not run any more.`"
              :action="() => remove(row.original.name)"
            />
          </template>
        </div>
      </template>
    </UTable>
    <JobForm
      v-if="edited"
      :job="edited === 'new' ? undefined : edited"
      :pending="pending"
      @save="save"
      @close="edited = undefined"
    />
    <JobRuns
      v-if="opened"
      :app-id="app.id"
      :name="opened"
      :readonly="readonly"
      @close="opened = undefined"
    />
  </div>
</template>
