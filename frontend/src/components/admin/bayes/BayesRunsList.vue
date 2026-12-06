<template>
  <v-card class="mt-6">
    <v-data-table-server
      v-model:page="page"
      v-model:expanded="expanded"
      :headers="headers"
      :items="runs"
      class="elevation-0"
      :items-length="total"
      :items-per-page-options="itemsPerPageOptions"
      :loading="loading"
      mobile-breakpoint="md"
      show-expand
      item-value="id"
      @update:options="updateOptions"
      @update:expanded="loadDetails"
    >
      <template #top>
        <v-toolbar flat density="comfortable" color="transparent">
          <v-toolbar-title class="text-subtitle-1">{{
            $gettext('History')
          }}</v-toolbar-title>
          <v-select
            v-model="filters.mode"
            :items="modeItems"
            clearable
            :label="$gettext('Mode')"
            variant="outlined"
            hide-details
            density="compact"
            style="max-width: 200px"
            class="mr-2"
          />
          <v-select
            v-model="filters.status"
            :items="statusItems"
            clearable
            :label="$gettext('Status')"
            variant="outlined"
            hide-details
            density="compact"
            style="max-width: 200px"
            class="mr-2"
          />
        </v-toolbar>
      </template>
      <template #[`item.mode`]="{ item }">
        {{ item.mode === 'live' ? $gettext('Learning') : $gettext('Dry run') }}
      </template>
      <template #[`item.status`]="{ item }">
        <v-chip
          :color="item.status === 'ok' ? 'success' : 'error'"
          size="small"
          label
        >
          {{
            item.status === 'ok' ? $gettext('Successful') : $gettext('Failed')
          }}
        </v-chip>
      </template>
      <template #[`item.started`]="{ item }">
        {{ $date(item.started) }}
      </template>
      <template #[`item.spam`]="{ item }">
        {{ item.spam_candidates }} / {{ item.spam_learned }}
      </template>
      <template #[`item.ham`]="{ item }">
        {{ item.ham_candidates }} / {{ item.ham_learned }}
      </template>
      <template #expanded-row="{ item, columns }">
        <tr>
          <td :colspan="columns.length" class="py-2">
            <v-progress-linear v-if="!details[item.id]" indeterminate />
            <div v-else>
              <div v-if="details[item.id].message" class="mb-2 text-error">
                {{ details[item.id].message }}
              </div>
              <div class="mb-2 text-medium-emphasis">
                {{ settingsText(details[item.id].settings) }}
              </div>
              <div v-if="!details[item.id].users.length">
                {{ $gettext('No mailbox had candidate messages.') }}
              </div>
              <v-table v-else density="compact">
                <thead>
                  <tr>
                    <th>{{ $gettext('Mailbox') }}</th>
                    <th>{{ $gettext('Spam found') }}</th>
                    <th>{{ $gettext('Spam used') }}</th>
                    <th>{{ $gettext('Ham found') }}</th>
                    <th>{{ $gettext('Ham used') }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="entry in details[item.id].users" :key="entry.id">
                    <td>{{ entry.user }}</td>
                    <td>{{ entry.spam_candidates }}</td>
                    <td>{{ entry.spam_selected }}</td>
                    <td>{{ entry.ham_candidates }}</td>
                    <td>{{ entry.ham_selected }}</td>
                  </tr>
                </tbody>
              </v-table>
            </div>
          </td>
        </tr>
      </template>
    </v-data-table-server>
  </v-card>
</template>

<script setup lang="js">
import { reactive, ref, watch } from 'vue'
import { useGettext } from 'vue3-gettext'
import bayesApi from '@/api/bayes'

const { $gettext } = useGettext()
const loading = ref(false)
const runs = ref([])
const total = ref(0)
const page = ref(1)
const expanded = ref([])
const details = reactive({})
const filters = reactive({ mode: null, status: null })
let options = null

const modeItems = [
  { value: 'dry', title: $gettext('Dry run') },
  { value: 'live', title: $gettext('Learning') },
]
const statusItems = [
  { value: 'ok', title: $gettext('Successful') },
  { value: 'failed', title: $gettext('Failed') },
]

const headers = [
  { title: $gettext('Started'), key: 'started', nowrap: true },
  { title: $gettext('Mode'), key: 'mode' },
  { title: $gettext('Status'), key: 'status' },
  { title: $gettext('Spam found / learned'), key: 'spam', sortable: false },
  { title: $gettext('Ham found / learned'), key: 'ham', sortable: false },
  { title: $gettext('Host'), key: 'host', sortable: false },
  { title: '', key: 'data-table-expand' },
]
const itemsPerPageOptions = [
  { value: 10, title: '10' },
  { value: 25, title: '25' },
  { value: 50, title: '50' },
]

function settingsText(settings) {
  return Object.entries(settings || {})
    .map(([key, value]) => `${key}=${value}`)
    .join('  ')
}

function updateOptions(newOptions) {
  options = newOptions
  fetchRuns()
}

function fetchRuns() {
  if (!options) {
    return
  }
  const sortBy = options.sortBy || []
  const ordering = sortBy.length
    ? (sortBy[0].order === 'desc' ? '-' : '') + sortBy[0].key
    : undefined
  const params = {
    ordering,
    page: options.page,
    page_size: options.itemsPerPage,
    ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
  }
  loading.value = true
  bayesApi
    .getRuns(params)
    .then((response) => {
      runs.value = response.data.results
      total.value = response.data.count
    })
    .finally(() => {
      loading.value = false
    })
}

function loadDetails(ids) {
  ids.forEach((id) => {
    if (!details[id]) {
      bayesApi.getRun(id).then((response) => {
        details[id] = response.data
      })
    }
  })
}

watch(filters, () => {
  page.value = 1
  fetchRuns()
})
</script>
