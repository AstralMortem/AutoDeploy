<script setup lang="ts">
import type { MonitoringImport } from '~/utils/types'

/** Dashboards and alert rules from files of Grafana, Prometheus or AutoDeploy. */
const open = ref(false)
const files = ref<File[] | null>([])
const result = ref<MonitoringImport>()
const problems = ref<string[]>([])
const { pending, run } = useAction()

const found = computed(() => [
  ...(result.value?.dashboards ?? []).map(body => ({ body, url: '/dashboards', icon: 'i-lucide-chart-line', detail: formatCount(body.content.panels.length, 'panel') })),
  ...(result.value?.rules ?? []).map(body => ({ body, url: '/alerts/rules', icon: 'i-lucide-bell', detail: describeRule(body) }))
])

function reset() {
  files.value = []
  result.value = undefined
  problems.value = []
}
watch(open, isOpen => isOpen && reset())

watch(files, (chosen) => {
  result.value = undefined
  problems.value = []
  if (!chosen?.length) return
  return run(async () => {
    const all: MonitoringImport = { dashboards: [], rules: [], notes: [], yaml: '' }
    const parts: string[] = []
    for (const file of chosen) {
      try {
        const part = await api<MonitoringImport>('/monitoring/convert', { method: 'POST', body: { content: await file.text() } })
        all.dashboards.push(...part.dashboards)
        all.rules.push(...part.rules)
        all.notes.push(...part.notes)
        if (part.yaml) parts.push(part.yaml)
      } catch (error) {
        all.notes.push(`${file.name}: ${errorMessage(error)}`)
      }
    }
    // One file is one document. Several would repeat the keys at the top.
    all.yaml = parts.length === 1 ? parts[0]! : ''
    if (files.value === chosen) result.value = all
  })
})

const save = () => run(async () => {
  problems.value = []
  const failed: typeof found.value = []
  for (const item of found.value) {
    try {
      await api(item.url, { method: 'POST', body: item.body })
    } catch (error) {
      failed.push(item)
      const message = errorMessage(error)
      problems.value.push(message.includes(item.body.name) ? message : `${item.body.name}: ${message}`)
    }
  }
  await refreshNuxtData()
  if (!failed.length) {
    open.value = false
    useToast().add({ title: 'Imported', color: 'success', icon: 'i-lucide-check' })
    return
  }
  // What was saved must not be saved again.
  const { dashboards, rules } = result.value!
  result.value = {
    ...result.value!,
    dashboards: dashboards.filter(item => failed.some(({ body }) => body === item)),
    rules: rules.filter(item => failed.some(({ body }) => body === item))
  }
})
</script>

<template>
  <UModal
    v-model:open="open"
    title="Import dashboards and alerts"
    description="From Grafana, Prometheus or Loki rule files, or an autodeploy.yaml. Nothing is saved until you confirm."
  >
    <UButton
      color="neutral"
      variant="soft"
      icon="i-lucide-upload"
      label="Import"
    />
    <template #body>
      <div class="space-y-4">
        <UFileUpload
          v-model="files"
          multiple
          layout="list"
          accept=".json,.yaml,.yml"
          label="Drop files here"
          description="Dashboards as JSON, alert rules as JSON or YAML"
          class="w-full"
        />
        <ul
          v-if="found.length"
          class="max-h-60 space-y-2 overflow-auto rounded-md border border-default p-3 text-sm"
        >
          <li
            v-for="(item, index) in found"
            :key="index"
            class="flex items-center gap-2"
          >
            <UIcon
              :name="item.icon"
              class="shrink-0"
            />
            <span class="font-medium text-highlighted">{{ item.body.name }}</span>
            <span class="text-muted">{{ item.detail }}</span>
          </li>
        </ul>
        <UAlert
          v-if="problems.length"
          color="error"
          variant="subtle"
          title="Not saved"
        >
          <template #description>
            <ul class="max-h-48 list-disc space-y-1 overflow-auto ps-4">
              <li
                v-for="problem in problems"
                :key="problem"
              >
                {{ problem }}
              </li>
            </ul>
          </template>
        </UAlert>
        <ConversionResult
          v-if="result"
          :notes="result.notes"
          :yaml="result.yaml"
        />
        <UButton
          :label="found.length ? `Import ${found.length}` : 'Import'"
          :disabled="!found.length"
          :loading="pending"
          @click="save"
        />
      </div>
    </template>
  </UModal>
</template>
