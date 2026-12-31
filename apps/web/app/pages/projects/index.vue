<script setup lang="ts">
const isAdmin = useIsAdmin()
const linked = useRoute().query.repository
</script>

<template>
  <AppPage title="Projects">
    <template #actions>
      <ProjectForm v-if="isAdmin" />
    </template>
    <UAlert
      v-if="linked && !isAdmin"
      color="info"
      variant="subtle"
      icon="i-lucide-info"
      title="Only administrators can create projects"
      :description="`Ask one to deploy ${linked}.`"
      class="mb-4"
    />
    <ProjectGrid />
  </AppPage>
</template>
