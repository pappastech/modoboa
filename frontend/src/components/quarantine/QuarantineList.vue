<template>
  <v-card class="mt-6">
    <v-data-table-server
      v-model="selected"
      :headers="headers"
      :items="messages"
      :search="search"
      :loading="loading"
      :items-length="totalMessages"
      :page="currentPage"
      :items-per-page="itemsPerPageR"
      item-value="mailid"
      elevation="0"
      show-select
      return-object
      density="compact"
      :sort-by="sortByR"
      :row-props="getRowProps"
      :cell-props="getCellProps"
      @update:options="updatedOptions"
      @click:row="openMessage"
    >
      <template #top>
        <ListToolbar>
          <template #search>
            <v-text-field
              v-model="search"
              :placeholder="$gettext('Search in messages')"
              variant="outlined"
              single-line
              hide-details
              style="flex: 1 1 240px"
              clearable
              density="compact"
              @click:clear="fetchContent"
              @keyup.enter="fetchContent"
            >
              <template #prepend-inner>
                <v-btn icon variant="flat" size="small">
                  <v-icon icon="mdi-magnify"></v-icon>
                  <v-menu activator="parent">
                    <v-card>
                      <v-card-text>
                        <v-radio-group v-model="searchCriteria">
                          <v-radio
                            :label="$gettext('From address')"
                            value="from_addr"
                          ></v-radio>
                          <v-radio
                            :label="$gettext('Subject')"
                            value="subject"
                          ></v-radio>
                          <v-radio :label="$gettext('To')" value="to"></v-radio>
                          <v-radio
                            :label="$gettext('both')"
                            value="both"
                          ></v-radio>
                        </v-radio-group>
                      </v-card-text>
                    </v-card>
                  </v-menu>
                </v-btn>
              </template>
            </v-text-field>
          </template>
          <template #filters>
            <v-btn-toggle
              v-if="canViewAllMail"
              v-model="viewMode"
              mandatory
              density="compact"
              variant="outlined"
              divided
              color="primary"
              @update:model-value="fetchContent"
            >
              <v-btn value="held" size="small">
                {{ $gettext('Held') }}
              </v-btn>
              <v-btn value="all" size="small">
                {{ $gettext('All mail') }}
              </v-btn>
            </v-btn-toggle>
            <v-select
              v-model="typeFilter"
              variant="outlined"
              :items="messageTypes"
              class="flex-grow-0"
              density="compact"
              item-title="label"
              item-value="key"
              chips
              hide-details
              @update:model-value="fetchContent"
            >
              <template #chip="{ props, internalItem }">
                <span class="mr-2">{{ $gettext('Display') }}</span>
                <v-chip
                  v-bind="props"
                  :color="internalItem.raw.color"
                  :text="internalItem.raw.label"
                  label
                ></v-chip>
              </template>
              <template #item="{ props, internalItem }">
                <v-list-item v-bind="props" title="">
                  <v-chip :color="internalItem.raw.color" label>
                    {{ internalItem.raw.label }}
                  </v-chip>
                </v-list-item>
              </template>
            </v-select>
            <v-select
              v-model="refreshInterval"
              variant="outlined"
              :items="refreshOptions"
              :label="$gettext('Auto refresh')"
              prepend-inner-icon="mdi-refresh"
              class="flex-grow-0"
              style="width: 170px"
              density="compact"
              hide-details
            />
          </template>
          <template #tools>
            <v-btn
              color="success"
              variant="tonal"
              icon="mdi-check"
              size="small"
              :disabled="selected.length === 0 || selectionHasDelivered"
              :title="$gettext('Release selection')"
              :loading="loading"
              @click="releaseSelection"
            >
            </v-btn>
            <v-btn
              color="error"
              variant="tonal"
              icon="mdi-trash-can"
              size="small"
              :disabled="selected.length === 0"
              :title="$gettext('Delete selection')"
              :loading="loading"
              @click="deleteSelection"
            >
            </v-btn>
            <v-btn
              v-if="manualLearningEnabled"
              size="small"
              variant="tonal"
              icon
              :disabled="selected.length === 0"
            >
              <v-icon icon="mdi-cog" />
              <v-menu activator="parent">
                <v-list>
                  <v-list-item
                    :title="$gettext('Mark as spam')"
                    @click="markSelectionAsSpam"
                  />
                  <v-list-item
                    :title="$gettext('Mark as not spam')"
                    @click="markSelectionAsHam"
                  />
                </v-list>
              </v-menu>
            </v-btn>
          </template>
        </ListToolbar>
      </template>
      <template #[`item.type`]="{ item }">
        <v-chip :color="getTypeColor(item.type)" size="small" label>
          {{ item.type }}
        </v-chip>
      </template>
      <template #[`item.delivery`]="{ item }">
        {{ getDeliveryLabel(item.delivery) }}
      </template>
      <template #[`item.status`]="{ item }">
        <v-icon
          v-if="item.status"
          :icon="getStatusIcon(item)"
          :title="getStatusTitle(item)"
          size="small"
        />
      </template>
      <template #[`item.from_address`]="{ item }">
        <span :title="item.from_address">
          {{ $truncate(item.from_address, 30) }}
        </span>
      </template>
      <template #[`item.subject`]="{ item }">
        <span :title="item.subject">
          {{ $truncate(item.subject, 30) }}
        </span>
      </template>
      <template #[`item.datetime`]="{ item }">
        {{ $date(item.datetime) }}
      </template>
      <template #bottom>
        <div class="d-flex flex-wrap align-center">
          <div class="px-4 py-1 text-caption text-medium-emphasis">
            <div class="d-flex flex-wrap align-center ga-3">
              <span class="font-weight-bold">{{ $gettext('Type') }}</span>
              <span
                v-for="entry in typeLegend"
                :key="entry.key"
                class="d-inline-flex align-center ga-1"
              >
                <v-chip :color="entry.color" size="x-small" label>
                  {{ entry.key }}
                </v-chip>
                {{ entry.label }}
              </span>
            </div>
            <div class="d-flex flex-wrap align-center ga-3 mt-1">
              <span class="font-weight-bold">{{ $gettext('Status') }}</span>
              <span
                v-for="entry in statusLegend"
                :key="entry.icon"
                class="d-inline-flex align-center ga-1"
              >
                <v-icon :icon="entry.icon" size="small" />
                {{ entry.label }}
              </span>
            </div>
          </div>
          <v-spacer />
          <v-data-table-footer />
        </div>
      </template>
    </v-data-table-server>
    <ConfirmDialog ref="learningRecipientRef">
      <v-radio-group v-model="learningDatabase" class="mt-4" hide-details>
        <v-radio
          v-for="lrcpt in learningRecipients"
          :key="lrcpt.value"
          :value="lrcpt.value"
          :label="lrcpt.title"
        >
        </v-radio>
      </v-radio-group>
    </ConfirmDialog>
  </v-card>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import ListToolbar from '@/components/tools/ListToolbar.vue'
import { useGettext } from 'vue3-gettext'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import debounce from 'debounce'
import { useAuthStore, useBusStore } from '@/stores'
import { useAmavis } from '@/composables/amavis'
import ConfirmDialog from '@/components/tools/ConfirmDialog'
import api from '@/api/amavis'
import constants from '@/constants'

const { $gettext } = useGettext()
const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const { displayNotification } = useBusStore()
const { manualLearningEnabled, learningRecipients } = await useAmavis()

// Filters, search, sort and page are kept for the browser session, so coming
// back from a message shows the list as it was left.
const STATE_KEY = 'quarantineListState'
const loadState = () => {
  try {
    return JSON.parse(sessionStorage.getItem(STATE_KEY)) || {}
  } catch {
    return {}
  }
}
const saved = loadState()

const currentPage = ref(saved.page || 1)
const itemsPerPageR = ref(saved.itemsPerPage || 10)
const learningDatabase = ref(null)
const learningRecipientRef = ref(null)
const loading = ref(false)
const messages = ref([])
const search = ref(saved.search || '')
const searchCriteria = ref(saved.criteria || 'both')
const selected = ref([])
const sortByR = ref(
  Array.isArray(saved.sortBy) && saved.sortBy.length
    ? saved.sortBy
    : [{ key: 'datetime', order: 'desc' }]
)
const totalMessages = ref(0)
const typeFilter = ref(saved.typeFilter || 'all')
const viewMode = ref(
  saved.viewMode === 'all' && authStore.authUser.role !== constants.USER
    ? 'all'
    : 'held'
)

// Auto refresh: off by default, remembered in this browser
const refreshOptions = [
  { title: $gettext('Off'), value: 0 },
  { title: $gettext('Every 10 seconds'), value: 10 },
  { title: $gettext('Every 30 seconds'), value: 30 },
  { title: $gettext('Every 60 seconds'), value: 60 },
]
const storedRefresh = Number(localStorage.getItem('quarantineRefresh'))
const refreshInterval = ref(
  refreshOptions.some((opt) => opt.value === storedRefresh) ? storedRefresh : 0
)
let refreshTimer = null

// Copies of delivered mail are only available to administrators
const canViewAllMail = authStore.authUser.role !== constants.USER

const selectionHasDelivered = computed(() =>
  selected.value.some((item) => ['C', 'Y'].includes(item.type))
)

const messageTypes = [
  { color: '', key: 'all', label: 'All' },
  { color: 'success', key: 'C', label: 'Clean' },
  { color: 'error', key: 'S', label: 'Spam' },
  { color: 'warning', key: 'Y', label: 'Spammy' },
  { color: 'error', key: 'V', label: 'Virus' },
  { color: 'warning', key: 'H', label: 'Bad Header' },
  { color: 'warning', key: 'M', label: 'Bad MIME' },
  { color: 'warning', key: 'B', label: 'Banned' },
  { color: 'warning', key: 'O', label: 'Over sized' },
  { color: 'warning', key: 'T', label: 'MTA error' },
  { color: '', key: 'U', label: 'Unchecked' },
]

const headers = [
  { title: '', key: 'type', width: '5%' },
  { title: '', key: 'status', width: '5%' },
  { title: $gettext('Score'), key: 'score' },
  { title: $gettext('Delivery'), key: 'delivery', sortable: false },
  { title: $gettext('To'), key: 'to_address' },
  { title: $gettext('From'), key: 'from_address' },
  { title: $gettext('Subject'), key: 'subject' },
  { title: $gettext('Date'), key: 'datetime' },
]

watch(
  () => route.query.requests,
  () => {
    fetchContent()
  }
)

const getRowProps = ({ item }) => {
  return {
    class: item.style,
  }
}

const getCellProps = () => {
  return { class: 'clickable' }
}

const getTypeColor = (value) => {
  if (['S', 'V'].includes(value)) {
    return 'error'
  }
  if (['Y', 'H', 'M', 'B', 'O', 'T'].includes(value)) {
    return 'warning'
  }
  if (value === 'C') {
    return 'success'
  }
  return ''
}

const getDeliveryLabel = (value) => {
  const labels = {
    P: $gettext('Delivered'),
    D: $gettext('Discarded'),
    B: $gettext('Bounced'),
    R: $gettext('Rejected'),
    T: $gettext('Temporary failure'),
  }
  return labels[value] || ''
}

const typeLegend = messageTypes.filter((entry) => entry.key !== 'all')

const statusLegend = [
  { icon: 'mdi-reply', label: $gettext('Message released') },
  { icon: 'mdi-thumb-down-outline', label: $gettext('Message marked as spam') },
  {
    icon: 'mdi-thumb-up-outline',
    label: $gettext('Message marked as non-spam'),
  },
]

const getStatusIcon = (item) => {
  if (item.status === 'R') {
    return 'mdi-reply'
  }
  if (item.status === 'S') {
    return 'mdi-thumb-down-outline'
  }
  if (item.status === 'H') {
    return 'mdi-thumb-up-outline'
  }
  return ''
}

const getStatusTitle = (item) => {
  if (item.status === 'R') {
    return $gettext('Message released')
  }
  if (item.status === 'S') {
    return $gettext('Message marked as spam')
  }
  if (item.status === 'H') {
    return $gettext('Message marked as non-spam')
  }
  return ''
}

const updatedOptions = async ({ page, itemsPerPage, sortBy }) => {
  currentPage.value = page
  itemsPerPageR.value = itemsPerPage
  sortByR.value = sortBy
  fetchContent()
}

const _fetchContent = async (opts) => {
  // silent: background refresh, no spinner and the selection is kept
  const silent = opts?.silent === true
  if (!silent) {
    loading.value = true
  }
  const params = {
    page: currentPage.value || 1,
    page_size: itemsPerPageR.value || 10,
  }
  if (sortByR.value && sortByR.value.length) {
    params.ordering = sortByR.value
      .map((item) => (item.order !== 'asc' ? `-${item.key}` : item.key))
      .join(',')
  }
  if (search.value !== '') {
    params.search = search.value
    params.criteria = searchCriteria.value
  }
  if (typeFilter.value !== 'all') {
    params.msgtype = typeFilter.value
  }
  if (route.query?.requests === '1') {
    params.viewrequests = 1
  }
  if (canViewAllMail && viewMode.value === 'all') {
    params.view = 'all'
  }
  try {
    const resp = await api.getQuarantineContent(params)
    messages.value = resp.data.results
    totalMessages.value = resp.data.count
    if (silent) {
      selected.value = resp.data.results.filter((row) =>
        selected.value.some(
          (sel) => sel.mailid === row.mailid && sel.to_address === row.to_address
        )
      )
    } else {
      selected.value = []
    }
  } finally {
    if (!silent) {
      loading.value = false
    }
  }
}

const fetchContent = debounce(_fetchContent, 500)

const stopRefresh = () => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}

const startRefresh = () => {
  stopRefresh()
  if (refreshInterval.value > 0) {
    refreshTimer = setInterval(() => {
      if (!document.hidden && !loading.value) {
        _fetchContent({ silent: true }).catch(() => {})
      }
    }, refreshInterval.value * 1000)
  }
}

watch(refreshInterval, (value) => {
  localStorage.setItem('quarantineRefresh', String(value))
  startRefresh()
})

watch(
  [currentPage, itemsPerPageR, search, searchCriteria, sortByR, typeFilter, viewMode],
  () => {
    sessionStorage.setItem(
      STATE_KEY,
      JSON.stringify({
        page: currentPage.value,
        itemsPerPage: itemsPerPageR.value,
        search: search.value,
        criteria: searchCriteria.value,
        sortBy: sortByR.value,
        typeFilter: typeFilter.value,
        viewMode: viewMode.value,
      })
    )
  },
  { deep: true }
)

// The saved state only survives a trip to a message and back: going anywhere
// else forgets it, so opening Quarantine from the menu starts on Held.
onBeforeRouteLeave((to) => {
  if (to.name !== 'QuarantineMessageView') {
    sessionStorage.removeItem(STATE_KEY)
  }
})

onMounted(startRefresh)
onBeforeUnmount(stopRefresh)

const openMessage = (event, { item }) => {
  router.push({
    name: 'QuarantineMessageView',
    params: { mailid: item.mailid, rcpt: item.to_address },
  })
}

const prepareSelectionPayload = () => {
  const data = {
    selection: [],
  }
  for (const row of selected.value) {
    data.selection.push({ rcpt: row.to_address, mailid: row.mailid })
  }
  return data
}

const deleteSelection = async () => {
  loading.value = true
  const data = prepareSelectionPayload()
  try {
    await api.deleteSelection(data)
    fetchContent()
    displayNotification({ msg: $gettext('Selection deleted') })
  } finally {
    loading.value = false
  }
}

const releaseSelection = async () => {
  loading.value = true
  const data = prepareSelectionPayload()
  try {
    const resp = await api.releaseSelection(data)
    fetchContent()
    if (resp.data.status === 'pending') {
      displayNotification({ msg: $gettext('Release request sent') })
    } else {
      displayNotification({ msg: $gettext('Selection released') })
    }
  } finally {
    loading.value = false
  }
}

const markSelection = async (mtype) => {
  if (
    manualLearningEnabled.value &&
    authStore.authUser.role !== constants.USER
  ) {
    learningDatabase.value = learningRecipients.value[0]?.value
    await learningRecipientRef.value.open(
      $gettext('Learning database'),
      $gettext('Which database should be used for this learning:'),
      { width: 600, noconfirm: true }
    )
  }
  loading.value = true
  const data = prepareSelectionPayload()
  data.type = mtype
  if (learningDatabase.value) {
    data.database = learningDatabase.value
  }
  try {
    await api.markMessageSelection(data)
    displayNotification({ msg: $gettext('Selection is being processed...') })
    selected.value = []
  } finally {
    loading.value = false
  }
}

const markSelectionAsSpam = async () => {
  await markSelection('spam')
}

const markSelectionAsHam = async () => {
  await markSelection('ham')
}
</script>

<style lang="scss">
.unseen {
  font-weight: bold;
}
.clickable {
  cursor: pointer;
}
</style>
