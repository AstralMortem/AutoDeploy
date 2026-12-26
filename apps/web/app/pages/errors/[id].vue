<script setup lang="ts">
import type { ErrorIssueDetails, IssueStatus, ObservabilityStatus } from '~/utils/types'

const id = useRoute().params.id as string
const { data, refresh, error } = await useApi<ErrorIssueDetails>(`/errors/${id}`)
if (error.value) throw createError({ statusCode: 404, message: 'This error is gone. Errors not seen for 30 days are deleted.', fatal: true })
await useApi<ObservabilityStatus>('/observability', { key: 'observability' })

const issue = computed(() => data.value!.issue)
const { pending, run } = useAction()
const setStatus = (status: IssueStatus) => run(async () => {
  await setIssueStatus(id, status)
  await refresh()
})

const index = ref(0)
const choices = computed(() => data.value!.events.map((event, value) => ({ label: formatTime(event.at), value })))
const event = computed(() => data.value!.events[index.value])
const content = computed(() => event.value?.content)
const facts = computed(() => content.value && {
  Transaction: content.value.transaction,
  Release: content.value.release,
  Environment: content.value.environment,
  Server: content.value.server_name,
  SDK: content.value.sdk
})
</script>

<template>
  <AppPage title="Error">
    <template #leading>
      <UButton
        color="neutral"
        variant="ghost"
        size="sm"
        icon="i-lucide-arrow-left"
        label="Errors"
        to="/errors"
      />
    </template>
    <template #actions>
      <UButton
        v-if="issue.status !== 'open'"
        color="neutral"
        variant="soft"
        icon="i-lucide-rotate-ccw"
        label="Open again"
        :loading="pending"
        @click="setStatus('open')"
      />
      <template v-else>
        <UButton
          color="neutral"
          variant="soft"
          icon="i-lucide-bell-off"
          label="Ignore"
          :loading="pending"
          @click="setStatus('ignored')"
        />
        <UButton
          icon="i-lucide-check"
          label="Resolve"
          :loading="pending"
          @click="setStatus('resolved')"
        />
      </template>
    </template>

    <div class="space-y-2">
      <div class="flex flex-wrap items-center gap-2">
        <UBadge
          :color="levelColor(issue.level)"
          variant="subtle"
          :label="issue.level"
        />
        <UBadge
          v-if="issue.status !== 'open'"
          color="neutral"
          variant="subtle"
          :label="issue.status"
        />
        <h1 class="min-w-0 break-words text-lg font-semibold text-highlighted">
          {{ issue.title }}
        </h1>
      </div>
      <p class="text-sm text-muted">
        <ULink
          :to="`/applications/${issue.application_id}`"
          class="text-highlighted"
        >{{ issue.application }}</ULink>
        in {{ issue.place }}. Seen {{ issue.count.toLocaleString('en') }} {{ issue.count === 1 ? 'time' : 'times' }},
        first {{ formatAgo(issue.first_seen) }}, last {{ formatAgo(issue.last_seen) }}.
      </p>
      <USelect
        v-if="choices.length > 1"
        v-model="index"
        :items="choices"
        aria-label="Occurrence"
        class="w-64"
      />
    </div>

    <!-- One element: the page would squeeze separate cards to fit the window. -->
    <div
      v-if="event && content && facts"
      class="space-y-4"
    >
      <UAlert
        v-if="content.message && !content.exceptions.length"
        color="neutral"
        variant="subtle"
        :title="content.message"
      />
      <StackTrace
        v-for="(exception, number) in content.exceptions.toReversed()"
        :key="`${index}-${number}`"
        :exception="exception"
      />
      <div class="grid gap-4 lg:grid-cols-2">
        <UCard title="Details">
          <DetailList :values="{ ...facts, ...content.tags }" />
        </UCard>
        <UCard
          v-if="content.request.url"
          title="Request"
          :description="`${content.request.method} ${content.request.url}`"
        >
          <DetailList :values="{ ...content.request.headers, body: content.request.data }" />
        </UCard>
        <UCard
          v-if="Object.keys(content.user).length"
          title="User"
        >
          <DetailList :values="content.user" />
        </UCard>
        <UCard
          v-if="Object.keys(content.extra).length"
          title="Extra"
        >
          <DetailList :values="content.extra" />
        </UCard>
      </div>
      <UCard
        v-if="content.breadcrumbs.length"
        title="What happened before"
      >
        <LogView
          :lines="content.breadcrumbs.map(item => ({ prefix: item.category, text: item.message }))"
          :height="240"
        />
      </UCard>
      <EventContext
        :key="event.at"
        :app-id="issue.application_id"
        :event="event"
      />
    </div>
  </AppPage>
</template>
