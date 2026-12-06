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
            @update:model-value="resetName"
            :label="$gettext('Type')"
            variant="outlined"
            density="compact"
            hide-details
            style="max-width: 160px"
            class="mr-2"
          />
          <v-autocomplete
            v-if="form.kind === 'domain'"
            v-model="form.name"
            :items="availableDomains"
            :label="$gettext('Domain')"
            :no-data-text="$gettext('No matching domain')"
            variant="outlined"
            density="compact"
            clearable
            :error-messages="errors"
            style="max-width: 360px"
            class="mr-2"
            @update:model-value="errors = []"
          />
          <v-combobox
            v-else
            v-model="form.name"
            v-model:search="search"
            :items="mailboxItems"
            :loading="searching"
            :label="$gettext('Email address')"
            :no-data-text="$gettext('Type to search mailboxes')"
            variant="outlined"
            density="compact"
            clearable
            hide-no-data
            no-filter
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
import { computed, reactive, ref, watch } from 'vue'
import { useGettext } from 'vue3-gettext'
import { useBusStore, useDomainsStore } from '@/stores'
import accountsApi from '@/api/accounts'
import bayesApi from '@/api/bayes'

const { $gettext } = useGettext()
const { displayNotification } = useBusStore()
const domainsStore = useDomainsStore()

const loading = ref(true)
const working = ref(false)
const sources = ref([])
const errors = ref([])
const form = reactive({ kind: 'domain', name: '' })
const kindItems = [
  { value: 'domain', title: $gettext('Domain') },
  { value: 'mailbox', title: $gettext('Mailbox') },
]

// Domains that are not trusted yet; the dropdown filters them as you type.
const availableDomains = computed(() => {
  const trusted = new Set(
    sources.value.filter((s) => s.kind === 'domain').map((s) => s.name)
  )
  return (domainsStore.domains || [])
    .map((domain) => domain.name)
    .filter((name) => !trusted.has(name))
    .sort()
})

// Mailboxes are searched on the server as you type.
const search = ref('')
const searching = ref(false)
const mailboxItems = ref([])
let searchTimer = null
watch(search, (text) => {
  clearTimeout(searchTimer)
  if (!text || text.length < 2 || form.kind !== 'mailbox') {
    mailboxItems.value = []
    return
  }
  searchTimer = setTimeout(() => {
    searching.value = true
    accountsApi
      .getAll({ search: text, page_size: 20 })
      .then((response) => {
        const trusted = new Set(
          sources.value.filter((s) => s.kind === 'mailbox').map((s) => s.name)
        )
        mailboxItems.value = response.data.results
          .map((account) => account.username)
          .filter((name) => name.includes('@') && !trusted.has(name))
      })
      .finally(() => {
        searching.value = false
      })
  }, 250)
})

function resetName() {
  form.name = ''
  errors.value = []
  mailboxItems.value = []
}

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

domainsStore.getDomains()
load()
</script>
