<script setup lang="ts">
import type { Deployment } from '~/utils/types'

const props = defineProps<{ deployment: Deployment }>()
// repo@sha256:<64 hex> is unreadable; the first characters identify it.
const image = computed(() => props.deployment.image?.replace(/(@sha256:.{12}).*/, '$1'))
</script>

<template>
  <div
    v-if="deployment.ref"
    class="min-w-0"
  >
    <p class="font-mono text-xs">
      {{ deployment.commit_sha?.slice(0, 7) ?? deployment.ref }}
    </p>
    <p
      v-if="deployment.commit_message"
      class="max-w-64 truncate text-xs text-muted"
    >
      {{ deployment.commit_message.split('\n')[0] }}
    </p>
  </div>
  <span
    v-else
    class="font-mono text-xs"
  >{{ image ?? '…' }}</span>
</template>
