<script setup lang="ts">
import type { Application, GitHubCommit } from '~/utils/types'

const props = defineProps<{ app: Application, deploy: (ref: string) => Promise<unknown> }>()
const open = ref(false)
const target = ref('')
const commits = ref<GitHubCommit[]>([])

watch(open, async (isOpen) => {
  if (!isOpen || props.app.source !== 'github') return
  const query = { installation_id: props.app.installation_id, repository: props.app.repository, branch: props.app.branch }
  commits.value = await api<GitHubCommit[]>('/github/commits', { query }).catch(() => [])
})
</script>

<template>
  <UModal
    v-model:open="open"
    title="Deploy a specific version"
    description="A branch, a tag or a full commit id."
  >
    <UButton
      icon="i-lucide-chevron-down"
      aria-label="Deploy a specific version"
    />
    <template #body>
      <AppForm
        :schema="deployRefSchema"
        :state="{ target }"
        class="flex items-start gap-2"
        @submit="deploy(target)"
      >
        <UFormField
          name="target"
          class="flex-1"
        >
          <UInput
            v-model="target"
            placeholder="v1.2.0"
            aria-label="Branch, tag or commit"
            required
            autofocus
            class="w-full font-mono"
          />
        </UFormField>
        <UButton
          type="submit"
          label="Deploy"
        />
      </AppForm>
      <ul
        v-if="commits.length"
        class="mt-4 divide-y divide-default"
      >
        <li
          v-for="commit in commits"
          :key="commit.sha"
          class="flex items-center gap-3 py-2 text-sm"
        >
          <code class="text-xs text-muted">{{ commit.sha.slice(0, 7) }}</code>
          <span class="min-w-0 flex-1 truncate">{{ commit.message }}</span>
          <span class="text-xs text-muted">{{ formatAgo(commit.date) }}</span>
          <UButton
            size="xs"
            color="neutral"
            variant="soft"
            label="Deploy"
            @click="deploy(commit.sha)"
          />
        </li>
      </ul>
    </template>
  </UModal>
</template>
