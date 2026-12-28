<script setup lang="ts">
import type { AppJob } from '~/utils/types'

const props = defineProps<{ job?: AppJob, pending: boolean }>()
const emit = defineEmits<{ save: [job: AppJob], close: [] }>()
const state = reactive({
  name: props.job?.name ?? '',
  command: props.job?.command ?? '',
  schedule: props.job?.schedule ?? '',
  timeout_minutes: props.job?.timeout_minutes ?? 60
})
const examples = [
  { label: 'Every hour', value: '0 * * * *' },
  { label: 'Every night at 03:00', value: '0 3 * * *' },
  { label: 'Every Monday at 08:00', value: '0 8 * * mon' }
].map(({ label, value }) => ({ label, onSelect: () => { state.schedule = value } }))
</script>

<template>
  <UModal
    :open="true"
    :title="job ? `Edit ${job.name}` : 'New job'"
    description="Changes apply at once, without a deployment."
    @update:open="emit('close')"
  >
    <template #body>
      <AppForm
        :schema="jobSchema"
        :state="state"
        class="space-y-4"
        @submit="emit('save', { ...state, schedule: state.schedule.trim() || null })"
      >
        <UFormField
          label="Name"
          name="name"
          help="Lower-case letters, digits and dashes"
        >
          <UInput
            v-model="state.name"
            placeholder="clear-sessions"
            required
            class="w-full"
          />
        </UFormField>
        <UFormField
          label="Command"
          name="command"
          help="Runs in a shell"
        >
          <UTextarea
            v-model="state.command"
            placeholder="python manage.py clearsessions"
            :rows="2"
            required
            class="w-full"
            :ui="{ base: 'font-mono' }"
          />
        </UFormField>
        <UFormField
          label="Schedule"
          name="schedule"
          help="Minute, hour, day, month, weekday, in UTC. Leave empty to start it only by hand."
        >
          <UFieldGroup class="w-full">
            <UInput
              v-model="state.schedule"
              placeholder="0 3 * * *"
              class="w-full font-mono"
            />
            <UDropdownMenu :items="examples">
              <UButton
                color="neutral"
                variant="subtle"
                trailing-icon="i-lucide-chevron-down"
                label="Examples"
              />
            </UDropdownMenu>
          </UFieldGroup>
        </UFormField>
        <UFormField
          label="Stop it after, minutes"
          name="timeout_minutes"
        >
          <UInputNumber
            v-model="state.timeout_minutes"
            :min="1"
            :max="1440"
            class="w-full"
          />
        </UFormField>
        <UButton
          type="submit"
          label="Save"
          :loading="pending"
        />
      </AppForm>
    </template>
  </UModal>
</template>
