<script setup lang="ts">
import type { AppConfig } from '~/utils/types'

const state = defineModel<AppConfig>({ required: true })

// Volumes cannot be shared by two running containers.
watch(() => state.value.volumes.length, (count) => {
  if (count) state.value.strategy = 'recreate'
})
const isStatic = computed(() => state.value.source !== 'image' && state.value.build_strategy === 'static')
watch(isStatic, (value) => {
  if (value) state.value.port = 80
})
const strategies = computed(() => [
  { label: 'Rolling: start new, check health, then switch', value: 'rolling', disabled: state.value.volumes.length > 0 },
  { label: 'Recreate: stop old, then start new (downtime)', value: 'recreate' }
])
</script>

<template>
  <div class="space-y-4">
    <SourceFields v-model="state" />
    <BuildFields
      v-if="state.source !== 'image'"
      v-model="state"
    />
    <UFormField
      label="Start command"
      name="start_command"
      help="Runs in a shell instead of the image's own command. Leave empty to keep that one."
    >
      <UInput
        v-model="state.start_command as string"
        placeholder="celery -A app.worker worker"
        class="w-full font-mono"
      />
    </UFormField>
    <div class="grid gap-4 sm:grid-cols-3">
      <UFormField
        label="Port"
        name="port"
        help="Empty for background workers"
      >
        <UInputNumber
          v-model="state.port"
          :disabled="isStatic"
          :min="1"
          :max="65535"
          :format-options="{ useGrouping: false }"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Health check path"
        name="health_path"
        help="Empty: the port has to open"
      >
        <UInput
          v-model="state.health_path as string"
          placeholder="/health"
          :disabled="!state.port"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Health timeout, seconds"
        name="health_timeout"
      >
        <UInputNumber
          v-model="state.health_timeout"
          :min="5"
          :max="900"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Memory limit, MB"
        name="memory_mb"
      >
        <UInputNumber
          v-model="state.memory_mb"
          :min="16"
          :step="64"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="CPU limit, cores"
        name="cpus"
      >
        <UInputNumber
          v-model="state.cpus"
          :min="0.1"
          :step="0.1"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Metrics port"
        name="metrics_port"
        help="Only if it serves Prometheus metrics"
      >
        <UInputNumber
          v-model="state.metrics_port"
          :min="1"
          :max="65535"
          :format-options="{ useGrouping: false }"
          class="w-full"
        />
      </UFormField>
      <UFormField
        v-if="state.metrics_port"
        label="Metrics path"
        name="metrics_path"
      >
        <UInput
          v-model="state.metrics_path"
          required
          class="w-full"
        />
      </UFormField>
    </div>
    <UFormField
      label="Deployment strategy"
      name="strategy"
    >
      <USelect
        v-model="state.strategy"
        :items="strategies"
        class="w-full"
      />
    </UFormField>
    <fieldset class="space-y-2">
      <legend class="text-sm font-medium text-default">
        Persistent volumes
      </legend>
      <div
        v-for="(volume, index) in state.volumes"
        :key="index"
        class="flex items-start gap-2"
      >
        <UFormField
          :name="`volumes.${index}.name`"
          class="w-28 sm:w-48"
        >
          <UInput
            v-model="volume.name"
            placeholder="data"
            aria-label="Volume name"
            required
            class="w-full"
          />
        </UFormField>
        <UFormField
          :name="`volumes.${index}.path`"
          class="min-w-0 flex-1"
        >
          <UInput
            v-model="volume.path"
            placeholder="/var/lib/app"
            aria-label="Path in the container"
            required
            class="w-full"
          />
        </UFormField>
        <UButton
          color="neutral"
          variant="ghost"
          icon="i-lucide-x"
          aria-label="Remove volume"
          @click="state.volumes.splice(index, 1)"
        />
      </div>
      <UButton
        color="neutral"
        variant="soft"
        size="sm"
        icon="i-lucide-plus"
        label="Add volume"
        @click="state.volumes.push({ name: '', path: '' })"
      />
    </fieldset>
  </div>
</template>
