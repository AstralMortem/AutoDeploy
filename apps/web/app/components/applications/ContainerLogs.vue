<script setup lang="ts">
const props = defineProps<{ appId: string }>()

const { data, refresh, error, status } = useApi<string[]>(`/applications/${props.appId}/logs?tail=500`)
usePolling(refresh, 5_000)

// Docker prefixes each line with an RFC 3339 timestamp.
const lines = computed(() => (data.value ?? []).map((line) => {
  const space = line.indexOf(' ')
  return { prefix: new Date(line.slice(0, space)).toLocaleTimeString(), text: line.slice(space + 1) }
}))
</script>

<template>
  <UAlert
    v-if="error"
    color="error"
    variant="subtle"
    :title="errorMessage(error)"
  />
  <LogView
    v-else
    :lines="lines"
    :empty="data || status === 'success' ? 'The container has not written anything' : 'Loading'"
  />
</template>
