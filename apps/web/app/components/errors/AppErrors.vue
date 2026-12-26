<script setup lang="ts">
const props = defineProps<{ appId: string }>()
const { data: setup } = await useApi<{ dsn: string, public_dsn: string | null }>(`/applications/${props.appId}/errors/setup`)
</script>

<template>
  <div class="space-y-6">
    <IssueTable :app-id="appId" />
    <UCard
      v-if="setup"
      title="Connect the application"
      description="Install a Sentry SDK and start it without a DSN. The next deployment sets SENTRY_DSN, unless you set your own under Variables."
    >
      <div class="space-y-4">
        <UFormField
          label="SENTRY_DSN"
          help="For code that runs on this server"
        >
          <CopyField :value="setup.dsn" />
        </UFormField>
        <UFormField
          label="DSN for browsers"
          :help="setup.public_dsn ? 'Give it to the JavaScript SDK of a website, for example as a build variable. It is not a secret.' : undefined"
        >
          <CopyField
            v-if="setup.public_dsn"
            :value="setup.public_dsn"
          />
          <p
            v-else
            class="text-sm text-muted"
          >
            Set a domain for the panel under Settings first.
          </p>
        </UFormField>
      </div>
    </UCard>
  </div>
</template>
