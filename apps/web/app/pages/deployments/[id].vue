<script setup lang="ts">
import type { Deployment } from '~/utils/types'

const id = useRoute().params.id as string
const { data: deployment, refresh, error } = await useApi<Deployment>(`/deployments/${id}`)
if (error.value) throw createError({ statusCode: 404, message: 'Deployment not found', fatal: true })

const { pending, run } = useAction()
const app = computed(() => deployment.value!.application)

const canEdit = await useCanEdit(app.value.environment.project.id)

const cancel = () => run(() => api(`/deployments/${id}/cancel`, { method: 'POST' }), 'Cancelling')
const again = () => run(async () => {
  const created = await api<Deployment>(`/applications/${app.value.id}/deployments`, { method: 'POST' })
  await navigateTo(`/deployments/${created.id}`)
})
</script>

<template>
  <AppPage :title="`${app.name} deployment`">
    <template #trailing>
      <StatusBadge :status="deployment!.status" />
    </template>
    <template
      v-if="canEdit"
      #actions
    >
      <UButton
        v-if="isInProgress(deployment!.status)"
        color="error"
        variant="soft"
        icon="i-lucide-ban"
        label="Cancel"
        :loading="pending"
        @click="cancel"
      />
      <UButton
        v-else
        color="neutral"
        variant="soft"
        icon="i-lucide-rotate-cw"
        label="Deploy again"
        :loading="pending"
        @click="again"
      />
    </template>

    <UAlert
      v-if="deployment!.error"
      color="error"
      variant="subtle"
      icon="i-lucide-circle-x"
      :title="deployment!.error"
    />
    <dl class="grid gap-4 text-sm sm:grid-cols-4">
      <div>
        <dt class="text-muted">
          Application
        </dt>
        <dd>
          <ULink
            :to="`/applications/${app.id}`"
            class="text-highlighted"
          >
            {{ app.environment.project.name }} / {{ app.environment.name }} / {{ app.name }}
          </ULink>
        </dd>
      </div>
      <div>
        <dt class="text-muted">
          Source
        </dt>
        <dd><DeploymentSource :deployment="deployment!" /></dd>
      </div>
      <div>
        <dt class="text-muted">
          Trigger
        </dt>
        <dd>{{ deployment!.trigger }} by {{ deployment!.created_by }}</dd>
      </div>
      <div>
        <dt class="text-muted">
          Created
        </dt>
        <dd>{{ formatTime(deployment!.created_at) }}</dd>
      </div>
    </dl>
    <DeploymentLog
      :key="id"
      :deployment-id="id"
      @status="refresh()"
    />
  </AppPage>
</template>
