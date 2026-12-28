<script setup lang="ts">
import type { AlertRule } from '~/utils/types'

const isAdmin = useIsAdmin()
const { data, refresh, error } = await useApi<{ checked_at: string | null, rules: AlertRule[] }>('/alerts/rules')
usePolling(refresh, 15_000)
const edited = ref<AlertRule | 'new'>()
const { pending, run } = useAction()

const columns = [
  { accessorKey: 'name', header: 'Rule' },
  { id: 'condition', header: 'Alert when' },
  { accessorKey: 'status', header: 'Now' },
  { id: 'actions' }
]
// The worker checks every minute.
const isLate = computed(() => !!data.value?.checked_at && Date.now() - new Date(data.value.checked_at).getTime() > 300_000)

const toggle = (rule: AlertRule, enabled: boolean) => run(async () => {
  await api(`/alerts/rules/${rule.id}`, { method: 'PUT', body: { name: rule.name, enabled, content: rule.content } })
  await refresh()
})
const remove = async (rule: AlertRule) => {
  await api(`/alerts/rules/${rule.id}`, { method: 'DELETE' })
  await refresh()
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <p class="text-sm text-muted">
        Checked every minute{{ data?.checked_at ? `, last ${formatAgo(data.checked_at)}` : '' }}.
      </p>
      <div class="flex flex-wrap gap-2">
        <ExportMenu
          url="/alerts/rules/export"
          :formats="[{ label: 'For Grafana', value: 'grafana' }, { label: 'For Prometheus', value: 'prometheus' }, { label: 'autodeploy.yaml', value: 'autodeploy' }]"
        />
        <template v-if="isAdmin">
          <ImportMonitoring />
          <UButton
            icon="i-lucide-plus"
            label="New rule"
            @click="edited = 'new'"
          />
        </template>
      </div>
    </div>
    <UAlert
      v-if="error || isLate"
      color="error"
      variant="subtle"
      :title="error ? errorMessage(error) : 'The rules are not being checked. Is the worker running?'"
    />
    <UTable
      :data="data?.rules ?? []"
      :columns="columns"
      empty="No rules"
    >
      <template #name-cell="{ row }">
        <div class="max-w-md">
          <p class="flex items-center gap-2 font-medium text-highlighted">
            {{ row.original.name }}
            <UBadge
              v-if="row.original.content.severity === 'critical'"
              color="error"
              variant="subtle"
              size="sm"
              label="Critical"
            />
          </p>
          <p class="whitespace-normal text-sm text-muted">
            {{ row.original.content.description }}
          </p>
        </div>
      </template>
      <template #condition-cell="{ row }">
        {{ describeRule(row.original) }}
      </template>
      <template #status-cell="{ row }">
        <UBadge
          variant="subtle"
          v-bind="ruleLooks[row.original.status]"
        />
        <p
          v-if="row.original.error"
          class="max-w-xs whitespace-normal text-xs text-error"
        >
          {{ row.original.error }}
        </p>
        <p
          v-for="breach in row.original.breaches.slice(0, 5)"
          :key="breach.label + breach.since"
          class="text-xs text-muted"
        >
          {{ breach.label || 'Value' }}: {{ formatUnit(breach.value, row.original.content.unit) }}, {{ formatAgo(breach.since) }}
        </p>
        <p
          v-if="row.original.breaches.length > 5"
          class="text-xs text-muted"
        >
          and {{ row.original.breaches.length - 5 }} more
        </p>
      </template>
      <template #actions-cell="{ row }">
        <div
          v-if="isAdmin"
          class="flex items-center justify-end gap-2"
        >
          <USwitch
            :model-value="row.original.enabled"
            :disabled="pending"
            :aria-label="`${row.original.name} is on`"
            @update:model-value="toggle(row.original, $event)"
          />
          <UButton
            color="neutral"
            variant="ghost"
            size="sm"
            icon="i-lucide-pencil"
            :aria-label="`Edit ${row.original.name}`"
            @click="edited = row.original"
          />
          <ConfirmButton
            title="Delete rule"
            :description="`${row.original.name} is not checked any more, and its open alerts are closed.`"
            :action="() => remove(row.original)"
          />
        </div>
      </template>
    </UTable>
    <RuleEditor
      v-if="edited"
      :rule="edited === 'new' ? undefined : edited"
      @saved="refresh()"
      @close="edited = undefined"
    />
  </div>
</template>
