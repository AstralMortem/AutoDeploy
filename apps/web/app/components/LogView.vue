<script setup lang="ts">
/** Scrolls with new lines until the reader scrolls up. */
const props = withDefaults(defineProps<{ lines: { text: string, prefix?: string }[], empty?: string, height?: number }>(), { empty: undefined, height: 448 })

const box = useTemplateRef('box')
const following = ref(true)
const filter = ref('')
const visible = computed(() => {
  const needle = filter.value.toLowerCase()
  return needle ? props.lines.filter(line => line.text.toLowerCase().includes(needle)) : props.lines
})

function onScroll() {
  const { scrollTop, scrollHeight, clientHeight } = box.value!
  following.value = scrollHeight - scrollTop - clientHeight < 40
}
watch(() => [visible.value.length, props.lines.at(-1)?.text], async () => {
  await nextTick()
  if (following.value && box.value) box.value.scrollTop = box.value.scrollHeight
}, { immediate: true })

function download() {
  const url = URL.createObjectURL(new Blob([props.lines.map(line => line.text).join('\n')], { type: 'text/plain' }))
  Object.assign(document.createElement('a'), { href: url, download: 'log.txt' }).click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="space-y-2">
    <div class="flex gap-2">
      <UInput
        v-model="filter"
        icon="i-lucide-search"
        placeholder="Filter"
        aria-label="Filter log lines"
        class="flex-1"
      />
      <slot name="actions" />
      <UButton
        color="neutral"
        variant="soft"
        icon="i-lucide-download"
        aria-label="Download log"
        :disabled="!lines.length"
        @click="download"
      />
    </div>
    <div
      ref="box"
      role="log"
      tabindex="0"
      aria-label="Log output"
      :style="{ height: `${height}px` }"
      class="overflow-auto rounded-md border border-default bg-muted p-3 font-mono text-xs leading-5"
      @scroll="onScroll"
    >
      <p
        v-if="!visible.length"
        class="text-dimmed"
      >
        {{ filter ? 'No matching lines' : empty ?? 'No output yet' }}
      </p>
      <div
        v-for="(line, index) in visible"
        :key="index"
        class="flex gap-3 whitespace-pre-wrap break-all"
      >
        <span
          v-if="line.prefix"
          class="w-24 shrink-0 text-dimmed"
        >{{ line.prefix }}</span>
        <span>{{ line.text }}</span>
      </div>
    </div>
  </div>
</template>
