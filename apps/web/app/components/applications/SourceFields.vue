<script setup lang="ts">
import type { AppConfig } from '~/utils/types'

const state = defineModel<AppConfig>({ required: true })

const sources = [
  { label: 'GitHub', value: 'github', icon: 'i-simple-icons-github' },
  { label: 'Git URL', value: 'git', icon: 'i-lucide-git-branch' },
  { label: 'Image', value: 'image', icon: 'i-lucide-package' }
]
</script>

<template>
  <div class="space-y-4">
    <UFormField label="Source">
      <UTabs
        v-model="state.source"
        :items="sources"
        :content="false"
        color="neutral"
      />
    </UFormField>

    <UFormField
      v-if="state.source === 'image'"
      label="Image"
      name="image"
      help="For example nginx:alpine or ghcr.io/owner/app:1.2"
    >
      <UInput
        v-model="state.image as string"
        required
        class="w-full"
      />
    </UFormField>

    <template v-else-if="state.source === 'github'">
      <RepositoryFields v-model="state" />
      <USwitch
        v-model="state.auto_deploy"
        label="Deploy on push"
        description="Every push to this branch starts a deployment."
      />
      <UFormField
        v-if="state.auto_deploy"
        label="Only when these paths change"
        name="watch_paths"
        :error-pattern="/^watch_paths/"
        help="For monorepos. Globs from the repository root, such as apps/api/**. Empty: every push deploys."
      >
        <UInputTags
          v-model="state.watch_paths"
          placeholder="apps/api/**"
          add-on-blur
          class="w-full font-mono"
        />
      </UFormField>
    </template>

    <div
      v-else
      class="grid gap-4 sm:grid-cols-[1fr_12rem]"
    >
      <UFormField
        label="Repository URL"
        name="git_url"
        help="Public repositories only"
      >
        <UInput
          v-model="state.git_url as string"
          type="url"
          placeholder="https://gitlab.com/group/project.git"
          required
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Branch"
        name="branch"
      >
        <UInput
          v-model="state.branch as string"
          placeholder="main"
          required
          class="w-full"
        />
      </UFormField>
    </div>
  </div>
</template>
