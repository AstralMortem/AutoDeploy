<script setup lang="ts">
const props = defineProps<{ title: string, id?: string }>()
useHead({ title: () => props.title })
</script>

<template>
  <UDashboardPanel :id="id ?? 'main'">
    <template #header>
      <UDashboardNavbar :title="title">
        <template #leading>
          <UDashboardSidebarCollapse />
          <slot name="leading" />
        </template>
        <template #trailing>
          <slot name="trailing" />
        </template>
        <template #right>
          <slot name="actions" />
        </template>
      </UDashboardNavbar>
      <slot name="toolbar" />
    </template>
    <template #body>
      <slot />
    </template>
  </UDashboardPanel>
</template>
