<script setup lang="ts">
import type { CatalogEntry } from '~/utils/types'

const { data: entries } = await useApi<CatalogEntry[]>('/catalog')
const environment = useRoute().query.environment as string | undefined
const search = ref('')
const chosen = ref<CatalogEntry>()

const groups = computed(() => {
  const words = search.value.toLowerCase().trim()
  const found = (entries.value ?? []).filter(item => `${item.title} ${item.description}`.toLowerCase().includes(words))
  return Object.entries(Object.groupBy(found, item => item.category))
})
</script>

<template>
  <AppPage title="Catalog">
    <template #actions>
      <UInput
        v-model="search"
        icon="i-lucide-search"
        placeholder="Search"
        aria-label="Search the catalog"
        class="max-sm:w-44"
      />
    </template>
    <p class="text-sm text-muted">
      Ready applications from their official images. After that they are like your own: change their settings, variables and domains.
    </p>
    <UEmpty
      v-if="!groups.length"
      icon="i-lucide-search-x"
      title="Nothing found"
      description="Any other image works too: create an application and enter its name."
    />
    <section
      v-for="[category, items] in groups"
      :key="category"
      class="space-y-3"
    >
      <h2 class="font-semibold text-highlighted">
        {{ category }}
      </h2>
      <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <UPageCard
          v-for="item in items"
          :key="item.id"
          :icon="item.icon"
          :title="item.title"
          :description="item.description"
          variant="outline"
          :ui="{ container: 'h-full', wrapper: 'h-full', footer: 'mt-auto w-full pt-4' }"
        >
          <template #footer>
            <div class="flex items-center justify-between gap-2">
              <UButton
                label="Install"
                variant="soft"
                :aria-label="`Install ${item.title}`"
                @click="chosen = item"
              />
              <ULink
                :to="item.website"
                target="_blank"
                class="text-sm"
              >
                Website
              </ULink>
            </div>
          </template>
        </UPageCard>
      </div>
    </section>
    <InstallForm
      v-if="chosen"
      :entry="chosen"
      :environment-id="environment"
      @close="chosen = undefined"
    />
  </AppPage>
</template>
