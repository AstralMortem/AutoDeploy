<script setup lang="ts">
const props = defineProps<{ title: string, back?: { label: string, to: string } }>()
const offline = useOffline()
useHead({ title: () => props.title })
</script>

<template>
  <!-- The body is a flex column: without shrink-0 its parts are squeezed to fit the window. -->
  <UDashboardPanel
    id="main"
    :ui="{ body: '*:shrink-0' }"
  >
    <template #header>
      <!-- On a phone the actions show only their icons. The names stay for screen readers. -->
      <UDashboardNavbar :ui="{ right: 'max-sm:**:data-[slot=label]:sr-only' }">
        <template #leading>
          <UDashboardSidebarCollapse />
          <UButton
            v-if="back"
            color="neutral"
            variant="ghost"
            size="sm"
            icon="i-lucide-arrow-left"
            :label="back.label"
            :to="back.to"
            :ui="{ label: 'max-sm:sr-only' }"
          />
        </template>
        <template #title>
          <span class="truncate">{{ title }}</span>
        </template>
        <template #trailing>
          <slot name="trailing" />
        </template>
        <template #right>
          <slot name="actions" />
        </template>
      </UDashboardNavbar>
    </template>
    <template #body>
      <UAlert
        v-if="offline"
        color="warning"
        variant="subtle"
        icon="i-lucide-unplug"
        title="The panel does not answer"
        description="You see the last known state. It continues by itself."
      />
      <slot />
    </template>
  </UDashboardPanel>
</template>
