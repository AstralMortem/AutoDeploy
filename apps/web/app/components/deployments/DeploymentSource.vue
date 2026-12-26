<script setup lang="ts">
import type { Deployment } from '~/utils/types'

const props = defineProps<{ deployment: Deployment }>()
// repo@sha256:<64 hex> is unreadable; the first characters identify it.
const image = computed(() => props.deployment.image?.replace(/(@sha256:.{12}).*/, '$1'))
</script>

<template>
  <span class="font-mono text-xs">{{ image ?? '…' }}</span>
</template>
