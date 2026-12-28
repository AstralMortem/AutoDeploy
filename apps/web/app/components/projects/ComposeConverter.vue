<script setup lang="ts">
/** docker-compose.yml to autodeploy.yaml. */
const content = ref('')
const file = ref<File | null>(null)
const result = ref<{ yaml: string, notes: string[] }>()
const { pending, run } = useAction()

watch(file, async (chosen) => {
  if (chosen) content.value = await chosen.text()
})
watch(content, () => result.value = undefined)

const convert = () => run(async () => {
  result.value = await api('/github/convert/compose', { method: 'POST', body: { content: content.value } })
})
</script>

<template>
  <div class="space-y-4">
    <UFileUpload
      v-model="file"
      accept=".yaml,.yml"
      layout="list"
      label="docker-compose.yml"
      description="Drop the file here, or paste it below"
      class="w-full"
    />
    <UTextarea
      v-model="content"
      :rows="6"
      aria-label="Content of docker-compose.yml"
      placeholder="services:"
      class="w-full"
      :ui="{ base: 'font-mono text-xs' }"
    />
    <UButton
      label="Convert"
      :disabled="!content.trim()"
      :loading="pending"
      @click="convert"
    />
    <template v-if="result">
      <ConversionResult v-bind="result" />
      <p class="text-sm text-muted">
        Put this file into the root of the repository, then choose <strong>From GitHub</strong> above. It asks for the secrets.
      </p>
    </template>
  </div>
</template>
