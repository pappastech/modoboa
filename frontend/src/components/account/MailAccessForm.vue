<template>
  <v-card flat>
    <v-card-text>
      <v-switch
        v-model="form.allow_pop3"
        :label="$gettext('Allow POP3 access')"
        :disabled="!form.can_change"
        color="primary"
        hide-details
      />
      <p class="mt-2">
        {{
          $gettext(
            'Your mail is available over IMAP, which keeps your messages on the server and the same on every device you use. Most people should leave POP3 off.'
          )
        }}
      </p>
      <p class="mt-2">
        {{
          $gettext(
            'POP3 downloads your messages to one device and, depending on that mail program, can remove them from the server. Messages you download will not appear on your other devices. Turn it on only if you want that.'
          )
        }}
      </p>
      <v-alert
        v-if="!loading && !form.can_change"
        type="info"
        variant="tonal"
        density="compact"
        class="mt-4"
      >
        {{
          $gettext(
            'Changing this setting is not available. Contact your administrator if you need it changed.'
          )
        }}
      </v-alert>
    </v-card-text>
    <v-card-actions v-if="form.can_change" class="pa-4">
      <v-btn color="success" variant="flat" :loading="saving" @click="submit">
        {{ $gettext('Update') }}
      </v-btn>
    </v-card-actions>
  </v-card>
</template>

<script setup>
import { ref } from 'vue'
import { useGettext } from 'vue3-gettext'
import accountApi from '@/api/account'
import { useBusStore } from '@/stores/bus.store'

const { $gettext } = useGettext()
const busStore = useBusStore()

const form = ref({ allow_pop3: false, can_change: false })
const loading = ref(true)
const saving = ref(false)

async function submit() {
  saving.value = true
  try {
    const resp = await accountApi.setMailAccess({
      allow_pop3: form.value.allow_pop3,
    })
    form.value = resp.data
    busStore.displayNotification({
      type: 'success',
      msg: $gettext('Mail access updated'),
    })
  } finally {
    saving.value = false
  }
}

accountApi
  .getMailAccess()
  .then((resp) => {
    form.value = resp.data
  })
  .finally(() => {
    loading.value = false
  })
</script>
