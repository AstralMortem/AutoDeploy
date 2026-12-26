<script setup lang="ts">
const props = defineProps<{ deploymentId: string }>()
const emit = defineEmits<{ status: [status: string] }>()

const lines = ref<{ text: string, prefix: string }[]>([])
// Batch: a long log arrives as thousands of events, and each push would re-render the list.
let pending: typeof lines.value = []
const flush = setInterval(() => {
  if (pending.length) {
    lines.value = [...lines.value, ...pending]
    pending = []
  }
}, 200)

// EventSource reconnects by itself and sends Last-Event-ID, so the server resumes where it stopped.
const source = new EventSource(`/api/v1/deployments/${props.deploymentId}/stream`)
source.addEventListener('log', (event) => {
  const { stage, line } = JSON.parse(event.data)
  pending.push({ prefix: stage, text: line })
})
source.addEventListener('status', (event) => {
  const { status } = JSON.parse(event.data)
  emit('status', status)
  if (!isInProgress(status)) source.close()
})
onScopeDispose(() => {
  source.close()
  clearInterval(flush)
})
</script>

<template>
  <LogView :lines="lines" />
</template>
