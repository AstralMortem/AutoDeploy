<script setup lang="ts">
const isAdmin = useIsAdmin()
</script>

<template>
  <AppPage title="Projects">
    <template #actions>
      <ProjectForm v-if="isAdmin" />
    </template>
    <ProjectGrid />
  </AppPage>
</template>
