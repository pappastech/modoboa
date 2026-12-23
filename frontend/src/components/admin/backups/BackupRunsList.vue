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
            v-model="filters.category"
            :items="categoryItems"
            clearable
            :label="$gettext('Category')"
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
      <template #[`item.category`]="{ item }">
        <span class="text-capitalize">{{ categoryLabel(item.category) }}</span>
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
      <template #[`item.duration_seconds`]="{ item }">
        {{ formatDuration(item.duration_seconds) }}
      </template>
      <template #[`item.total_size`]="{ item }">
        {{ $filesize(item.total_size) }}
      </template>
      <template #expanded-row="{ item, columns }">
        <tr>
          <td :colspan="columns.length" class="py-2">
            <v-progress-linear v-if="!details[item.id]" indeterminate />
            <div v-else>
              <div v-if="details[item.id].message" class="mb-2 text-error">
                {{ details[item.id].message }}
              </div>
              <v-table density="compact">
                <thead>
                  <tr>
                    <th>{{ $gettext('Name') }}</th>
                    <th>{{ $gettext('File') }}</th>
                    <th>{{ $gettext('Size') }}</th>
                    <th>{{ $gettext('Result') }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="entry in details[item.id].items" :key="entry.id">
                    <td>{{ entry.name }}</td>
                    <td class="text-medium-emphasis">{{ entry.path }}</td>
                    <td>
                      {{
                        entry.size_bytes == null
                          ? ''
                          : $filesize(entry.size_bytes)
                      }}
                    </td>
                    <td :class="{ 'text-error': entry.status !== 'ok' }">
                      {{
                        entry.message ||
                        (entry.status === 'ok' ? 'OK' : $gettext('Failed'))
                      }}
                    </td>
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
import backupsApi from '@/api/backups'

const { $gettext } = useGettext()
const loading = ref(false)
const runs = ref([])
const total = ref(0)
const page = ref(1)
const expanded = ref([])
const details = reactive({})
const filters = reactive({ category: null, status: null })
let options = null

const categoryNames = {
  db: $gettext('Databases'),
  config: $gettext('Configuration'),
  mail: $gettext('Mail'),
  radicale: $gettext('Calendars and contacts'),
}
const categoryLabel = (category) => categoryNames[category] || category
const categoryItems = Object.entries(categoryNames).map(([value, title]) => ({
  value,
  title,
}))
const statusItems = [
  { value: 'ok', title: $gettext('Successful') },
  { value: 'failed', title: $gettext('Failed') },
]

const headers = [
  { title: $gettext('Category'), key: 'category' },
  { title: $gettext('Status'), key: 'status' },
  { title: $gettext('Started'), key: 'started', nowrap: true },
  { title: $gettext('Duration'), key: 'duration_seconds', sortable: false },
  { title: $gettext('Size'), key: 'total_size', sortable: false },
  { title: $gettext('Host'), key: 'host', sortable: false },
  { title: '', key: 'data-table-expand' },
]
const itemsPerPageOptions = [
  { value: 10, title: '10' },
  { value: 25, title: '25' },
  { value: 50, title: '50' },
]

function formatDuration(seconds) {
  if (seconds == null) {
    return ''
  }
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return minutes ? `${minutes} min ${rest} s` : `${rest} s`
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
  backupsApi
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
      backupsApi.getRun(id).then((response) => {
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
