<template>
  <AppPage title="Overview">
    <OpenAlerts />
    <ServerCards />
    <section class="space-y-3">
      <div class="flex items-center justify-between">
        <h2 class="font-semibold text-highlighted">
          Projects
        </h2>
        <ProjectForm />
      </div>
      <ProjectGrid />
    </section>
    <section class="space-y-3">
      <h2 class="font-semibold text-highlighted">
        Recent deployments
      </h2>
      <DeploymentTable :limit="8" />
    </section>
  </AppPage>
</template>
