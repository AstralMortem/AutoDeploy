<script setup lang="ts">
import type { DashboardVariable, Panel } from '~/utils/types'

/** The panels in their grid. Without `dashboardId` they can be edited. */
const props = defineProps<{ dashboardId?: string, variables: DashboardVariable[], hours: number, values: Record<string, string[]> }>()
const panels = defineModel<Panel[]>({ required: true })

const spans = { 3: 'lg:col-span-3', 4: 'lg:col-span-4', 6: 'lg:col-span-6', 8: 'lg:col-span-8', 12: 'lg:col-span-12' }
const editing = ref<number>()
const dragged = ref<number>()

function change(action: (list: Panel[]) => void) {
  const list = [...panels.value]
  action(list)
  panels.value = list
}
const move = (from: number, to: number) => change(list => list.splice(to, 0, ...list.splice(from, 1)))

function drop(to: number) {
  if (dragged.value !== undefined && dragged.value !== to) move(dragged.value, to)
  dragged.value = undefined
}
function save(panel: Panel) {
  change(list => list.splice(editing.value!, 1, panel))
  editing.value = undefined
}
const items = (index: number) => [
  [
    { label: 'Move back', icon: 'i-lucide-arrow-up', disabled: index === 0, onSelect: () => move(index, index - 1) },
    { label: 'Move forward', icon: 'i-lucide-arrow-down', disabled: index === panels.value.length - 1, onSelect: () => move(index, index + 1) },
    { label: 'Duplicate', icon: 'i-lucide-copy', onSelect: () => change(list => list.splice(index, 0, structuredClone(toRaw(list[index]!)))) }
  ],
  [{ label: 'Remove', icon: 'i-lucide-trash-2', color: 'error' as const, onSelect: () => change(list => list.splice(index, 1)) }]
]
</script>

<template>
  <div class="grid gap-4 lg:grid-cols-12">
    <div
      v-for="(panel, index) in panels"
      :key="index"
      class="min-w-0"
      :class="[spans[panel.width], dragged === index && 'opacity-50']"
      @dragover="dragged !== undefined && $event.preventDefault()"
      @drop.prevent="drop(index)"
    >
      <PanelCard
        :panel="panel"
        :hours="hours"
        :values="values"
        :dashboard-id="dashboardId"
        :index="index"
      >
        <template
          v-if="!dashboardId"
          #actions
        >
          <div class="flex shrink-0">
            <span
              draggable="true"
              class="hidden cursor-grab items-center px-1 lg:flex"
              title="Drag to move"
              @dragstart="dragged = index"
              @dragend="dragged = undefined"
            >
              <UIcon
                name="i-lucide-grip-vertical"
                class="text-muted"
              />
            </span>
            <UButton
              color="neutral"
              variant="ghost"
              size="sm"
              icon="i-lucide-pencil"
              :aria-label="`Edit ${panel.title}`"
              @click="editing = index"
            />
            <UDropdownMenu :items="items(index)">
              <UButton
                color="neutral"
                variant="ghost"
                size="sm"
                icon="i-lucide-ellipsis-vertical"
                :aria-label="`More for ${panel.title}`"
              />
            </UDropdownMenu>
          </div>
        </template>
      </PanelCard>
    </div>
    <PanelEditor
      v-if="editing !== undefined && panels[editing]"
      :panel="panels[editing]!"
      :variables="props.variables"
      :hours="hours"
      :values="values"
      @save="save"
      @close="editing = undefined"
    />
  </div>
</template>
