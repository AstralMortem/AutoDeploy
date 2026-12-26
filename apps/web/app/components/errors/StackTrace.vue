<script setup lang="ts">
import type { ErrorEvent } from '~/utils/types'

const props = defineProps<{ exception: ErrorEvent['content']['exceptions'][number] }>()

const all = ref(false)
const hasOwn = computed(() => props.exception.frames.some(frame => frame.in_app))
// The newest call first, which is where it broke.
const frames = computed(() => props.exception.frames.toReversed().filter(frame => all.value || !hasOwn.value || frame.in_app))
const items = computed(() => frames.value.map((frame, index) => ({ ...frame, value: String(index), label: frame.function })))
const opened = ref(['0'])
watch(all, () => opened.value = ['0'])

const lines = (frame: typeof frames.value[number]) => {
  const first = (frame.line ?? 1) - frame.before.length
  return [...frame.before, frame.code, ...frame.after].map((text, index) => ({ text, number: first + index, isCurrent: index === frame.before.length }))
}
</script>

<template>
  <UCard>
    <template #header>
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div class="min-w-0">
          <h2 class="font-semibold text-highlighted">
            {{ exception.type }}
            <UBadge
              v-if="!exception.handled"
              color="error"
              variant="subtle"
              size="sm"
              label="Unhandled"
            />
          </h2>
          <p class="whitespace-pre-wrap break-words text-sm">
            {{ exception.value }}
          </p>
        </div>
        <USwitch
          v-if="hasOwn && exception.frames.some(frame => !frame.in_app)"
          v-model="all"
          label="Also libraries"
        />
      </div>
    </template>
    <p
      v-if="!frames.length"
      class="text-sm text-muted"
    >
      No stack trace
    </p>
    <UAccordion
      v-model="opened"
      type="multiple"
      :items="items"
    >
      <template #default="{ item }">
        <span class="font-mono text-xs">
          <span class="text-muted">{{ item.file }}<template v-if="item.line">:{{ item.line }}</template> in</span>
          {{ item.function }}
        </span>
      </template>
      <template #content="{ item }">
        <div class="space-y-3 pb-4">
          <div
            v-if="item.code"
            class="overflow-x-auto rounded-md bg-muted py-2 font-mono text-xs leading-5"
          >
            <div
              v-for="line in lines(item)"
              :key="line.number"
              class="flex whitespace-pre px-3"
              :class="line.isCurrent && 'bg-error/10 text-highlighted'"
            >
              <span class="w-12 shrink-0 text-dimmed">{{ line.number }}</span>{{ line.text }}
            </div>
          </div>
          <DetailList :values="item.vars" />
        </div>
      </template>
    </UAccordion>
  </UCard>
</template>
