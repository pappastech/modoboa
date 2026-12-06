<template>
  <v-card class="mt-6">
    <v-card-title class="text-subtitle-1">
      {{ $gettext('Trusted sources') }}
    </v-card-title>
    <v-card-text>
      <p class="text-medium-emphasis mb-3">
        {{
          $gettext(
            'Only mail in these domains and mailboxes is used to train the spam filter. A domain covers all of its mailboxes.'
          )
        }}
      </p>
      <v-alert
        v-if="!loading && !sources.length"
        type="warning"
        variant="tonal"
        class="mb-3"
      >
        {{
          $gettext(
            'Nothing is trusted yet: the training batch has nothing to learn from.'
          )
        }}
      </v-alert>
      <div class="mb-3">
        <v-chip
          v-for="source in sources"
          :key="source.id"
          class="mr-2 mb-2"
          closable
          label
          :prepend-icon="
            source.kind === 'domain' ? 'mdi-domain' : 'mdi-account-outline'
          "
          @click:close="removeSource(source)"
        >
          {{ source.name }}
        </v-chip>
      </div>
      <v-form @submit.prevent="addSource">
        <div class="d-flex align-start">
          <v-select
            v-model="form.kind"
            :items="kindItems"
            :label="$gettext('Type')"
            variant="outlined"
            density="compact"
            hide-details
            style="max-width: 160px"
            class="mr-2"
          />
          <v-text-field
            v-model="form.name"
            :label="
              form.kind === 'domain'
                ? $gettext('Domain name')
                : $gettext('Email address')
            "
            variant="outlined"
            density="compact"
            :error-messages="errors"
            style="max-width: 360px"
            class="mr-2"
            @update:model-value="errors = []"
          />
          <v-btn
            type="submit"
            color="primary"
            :loading="working"
            :disabled="!form.name"
          >
            {{ $gettext('Add') }}
          </v-btn>
        </div>
      </v-form>
    </v-card-text>
  </v-card>
</template>

<script setup lang="js">
import { reactive, ref } from 'vue'
import { useGettext } from 'vue3-gettext'
import { useBusStore } from '@/stores'
import bayesApi from '@/api/bayes'

const { $gettext } = useGettext()
const { displayNotification } = useBusStore()

const loading = ref(true)
const working = ref(false)
const sources = ref([])
const errors = ref([])
const form = reactive({ kind: 'domain', name: '' })
const kindItems = [
  { value: 'domain', title: $gettext('Domain') },
  { value: 'mailbox', title: $gettext('Mailbox') },
]

function load() {
  return bayesApi
    .getSources()
    .then((response) => {
      sources.value = response.data
    })
    .finally(() => {
      loading.value = false
    })
}

function addSource() {
  working.value = true
  bayesApi
    .addSource({ kind: form.kind, name: form.name })
    .then(() => {
      form.name = ''
      displayNotification({ msg: $gettext('Trusted source added') })
      return load()
    })
    .catch((error) => {
      const data = error.response && error.response.data
      errors.value =
        data && data.name ? data.name : [$gettext('Could not add this source')]
    })
    .finally(() => {
      working.value = false
    })
}

function removeSource(source) {
  bayesApi.deleteSource(source.id).then(() => {
    displayNotification({ msg: $gettext('Trusted source removed') })
    load()
  })
}

load()
</script>
