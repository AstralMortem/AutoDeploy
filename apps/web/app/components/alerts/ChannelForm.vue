<script setup lang="ts">
import type { AlertChannel } from '~/utils/types'

const props = defineProps<{ channel?: AlertChannel }>()
const emit = defineEmits<{ saved: [], close: [] }>()

const state = reactive({
  name: props.channel?.name ?? '',
  kind: props.channel?.kind ?? 'webhook' as AlertChannel['kind'],
  chat_id: props.channel?.chat_id ?? '',
  min_level: props.channel?.min_level ?? 'info' as AlertChannel['min_level'],
  webhook_url: '',
  bot_token: ''
})
const keepsSecret = computed(() => props.channel?.kind === state.kind)
const { pending, run } = useAction()

const submit = () => run(async () => {
  const body = { ...state, webhook_url: state.webhook_url || null, bot_token: state.bot_token || null }
  const url = '/settings/alerting/channels'
  await api(props.channel ? `${url}/${props.channel.id}` : url, { method: props.channel ? 'PUT' : 'POST', body })
  emit('saved')
  emit('close')
}, 'Channel saved')
</script>

<template>
  <UModal
    :open="true"
    :title="channel ? 'Edit channel' : 'Add channel'"
    @update:open="emit('close')"
  >
    <template #body>
      <AppForm
        :schema="channelSchema(state.kind, keepsSecret)"
        :state="state"
        class="space-y-4"
        @submit="submit"
      >
        <UFormField
          label="Name"
          name="name"
        >
          <UInput
            v-model="state.name"
            required
            class="w-full"
          />
        </UFormField>
        <UFormField label="Kind">
          <USelect
            v-model="state.kind"
            :items="channelKinds"
            class="w-full"
          />
        </UFormField>
        <UFormField
          v-if="state.kind === 'webhook'"
          label="Webhook URL"
          name="webhook_url"
        >
          <UInput
            v-model="state.webhook_url"
            type="url"
            :required="!keepsSecret"
            autocomplete="off"
            :placeholder="keepsSecret ? 'Saved. Enter a URL to replace it' : 'https://hooks.slack.com/services/...'"
            class="w-full"
          />
        </UFormField>
        <template v-else>
          <UFormField
            label="Bot token"
            name="bot_token"
            help="From @BotFather"
          >
            <UInput
              v-model="state.bot_token"
              type="password"
              :required="!keepsSecret"
              autocomplete="off"
              :placeholder="keepsSecret ? 'Saved. Enter a token to replace it' : undefined"
              class="w-full"
            />
          </UFormField>
          <UFormField
            label="Chat id"
            name="chat_id"
            help="Of a person, group or channel. The person has to write to the bot first; add the bot to a group or channel."
          >
            <UInput
              v-model="state.chat_id"
              required
              class="w-full"
            />
          </UFormField>
        </template>
        <UFormField label="Gets">
          <USelect
            v-model="state.min_level"
            :items="channelLevels"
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
