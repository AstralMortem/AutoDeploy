<script setup lang="ts">
import type { RemoteBackups } from '~/utils/types'

const props = defineProps<{ remote: RemoteBackups | null }>()
const emit = defineEmits<{ saved: [] }>()
const state = reactive({
  endpoint: '', bucket: '', folder: 'autodeploy', region: 'us-east-1', access_key: '', keep: 30, ...props.remote, secret_key: ''
})
const { pending, run } = useAction()

async function save() {
  const body = { ...state, secret_key: state.secret_key || null }
  if (await run(() => api('/backups/remote', { method: 'PUT', body }), 'Connected. Existing backups are being copied')) {
    state.secret_key = ''
    emit('saved')
  }
}
async function disconnect() {
  await api('/backups/remote', { method: 'DELETE' })
  emit('saved')
}
</script>

<template>
  <UCard
    title="Copy to a bucket"
    description="Keeps a copy of every backup in S3 storage, such as AWS, Cloudflare R2, Backblaze or Hetzner. Use a private bucket: a backup contains the encryption key."
  >
    <AppForm
      :schema="remoteBackupsSchema(!!remote)"
      :state="state"
      class="grid gap-4 sm:grid-cols-2"
      @submit="save"
    >
      <UFormField
        label="Address of the storage"
        name="endpoint"
        class="sm:col-span-2"
      >
        <UInput
          v-model="state.endpoint"
          placeholder="https://s3.eu-central-1.amazonaws.com"
          required
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Bucket"
        name="bucket"
      >
        <UInput
          v-model="state.bucket"
          required
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Folder"
        name="folder"
        help="A different one for each server"
      >
        <UInput
          v-model="state.folder"
          required
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Region"
        name="region"
        help="For Cloudflare R2: auto"
      >
        <UInput
          v-model="state.region"
          required
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Copies to keep"
        name="keep"
      >
        <UInputNumber
          v-model="state.keep"
          :min="1"
          :max="3650"
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Access key"
        name="access_key"
      >
        <UInput
          v-model="state.access_key"
          autocomplete="off"
          required
          class="w-full"
        />
      </UFormField>
      <UFormField
        label="Secret key"
        name="secret_key"
      >
        <UInput
          v-model="state.secret_key"
          type="password"
          autocomplete="off"
          :required="!remote"
          :placeholder="remote ? 'Saved. Enter a key to replace it' : ''"
          class="w-full"
        />
      </UFormField>
      <div class="flex gap-2 sm:col-span-2">
        <UButton
          type="submit"
          :label="remote ? 'Update' : 'Connect'"
          :loading="pending"
        />
        <ConfirmButton
          v-if="remote"
          title="Disconnect the bucket"
          description="New backups stay on this server only. The copies in the bucket are not deleted."
          label="Disconnect"
          confirm-label="Disconnect"
          :action="disconnect"
        />
      </div>
    </AppForm>
  </UCard>
</template>
