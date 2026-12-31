<script setup lang="ts">
import type { AppConfig } from '~/utils/types'

const state = defineModel<AppConfig>({ required: true })
const strategies = [
  { label: 'Dockerfile', value: 'dockerfile', description: 'Build the image your repository describes' },
  { label: 'Automatic', value: 'auto', description: 'Detect the language, no Dockerfile needed' },
  { label: 'Static site', value: 'static', description: 'Run a build command and serve the files' }
]
</script>

<template>
  <div class="space-y-4">
    <URadioGroup
      v-model="state.build_strategy"
      :items="strategies"
      legend="Build"
      variant="card"
      orientation="horizontal"
    />
    <div class="grid gap-4 sm:grid-cols-2">
      <UFormField
        label="Build context"
        name="build_context"
        help="Directory in the repository, for example apps/api in a monorepo"
      >
        <UInput
          v-model="state.build_context"
          required
          class="w-full font-mono"
        />
      </UFormField>
      <UFormField
        v-if="state.build_strategy === 'dockerfile'"
        label="Dockerfile"
        name="dockerfile_path"
        help="Relative to the build context"
      >
        <UInput
          v-model="state.dockerfile_path"
          required
          class="w-full font-mono"
        />
      </UFormField>
      <UFormField
        v-else-if="state.build_strategy === 'static'"
        label="Output directory"
        name="static_output"
        help="Relative to the build context"
      >
        <UInput
          v-model="state.static_output"
          required
          class="w-full font-mono"
        />
      </UFormField>
    </div>
    <UFormField
      v-if="state.build_strategy === 'static'"
      label="Build command"
      name="build_command"
      help="Runs in node:24-alpine. Leave empty when the repository already contains the files."
    >
      <UInput
        v-model="state.build_command as string"
        placeholder="pnpm install --frozen-lockfile && pnpm build"
        class="w-full font-mono"
      />
    </UFormField>
  </div>
</template>
