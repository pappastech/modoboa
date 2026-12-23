<template>
  <v-row class="mt-2">
    <v-col v-if="!loading && !summary.length" cols="12">
      <v-alert type="info" variant="tonal">
        {{
          $gettext(
            'No backup has been reported yet. Backups appear here once the backup tool has run on this server.'
          )
        }}
      </v-alert>
    </v-col>
    <v-col
      v-for="item in summary"
      :key="item.category"
      cols="12"
      :md="summary.length > 3 ? 3 : 4"
    >
      <v-card :class="`backup-card backup-card--${item.state}`">
        <v-card-title class="d-flex align-center">
          <span class="text-capitalize">{{
            categoryLabel(item.category)
          }}</span>
          <v-spacer />
          <v-chip :color="stateColor(item.state)" size="small" label>
            {{ stateLabel(item.state) }}
          </v-chip>
        </v-card-title>
        <v-card-text>
          <div>
            <span class="text-medium-emphasis">{{
              $gettext('Last success')
            }}</span>:
            <strong v-if="item.last_success">{{
              $date(item.last_success.started)
            }}</strong>
            <strong v-else>{{ $gettext('never') }}</strong>
          </div>
          <div v-if="item.last_run && item.last_run.status === 'failed'">
            <span class="text-medium-emphasis">{{
              $gettext('Last attempt')
            }}</span>:
            <strong class="text-error">{{
              $date(item.last_run.started)
            }}</strong>
          </div>
          <div v-if="item.last_success">
            <span class="text-medium-emphasis">{{ $gettext('Size') }}</span>:
            {{ $filesize(item.last_success.total_size) }}
          </div>
          <div v-if="item.every_days">
            <span class="text-medium-emphasis">{{ $gettext('Every') }}</span>:
            {{
              $ngettext('%{n} day', '%{n} days', item.every_days, {
                n: item.every_days,
              })
            }}
          </div>
        </v-card-text>
      </v-card>
    </v-col>
  </v-row>
</template>

<script setup lang="js">
import { ref } from 'vue'
import { useGettext } from 'vue3-gettext'
import backupsApi from '@/api/backups'

const { $gettext } = useGettext()
const loading = ref(true)
const summary = ref([])

const categoryNames = {
  db: $gettext('Databases'),
  config: $gettext('Configuration'),
  mail: $gettext('Mail'),
  radicale: $gettext('Calendars and contacts'),
}
const stateLabels = {
  ok: $gettext('OK'),
  failing: $gettext('Failing'),
  overdue: $gettext('Overdue'),
  never_succeeded: $gettext('Never succeeded'),
}
const stateColors = {
  ok: 'success',
  failing: 'error',
  overdue: 'warning',
  never_succeeded: 'error',
}

const categoryLabel = (category) => categoryNames[category] || category
const stateLabel = (state) => stateLabels[state] || state
const stateColor = (state) => stateColors[state] || 'grey'

backupsApi
  .getSummary()
  .then((response) => {
    summary.value = response.data
  })
  .finally(() => {
    loading.value = false
  })
</script>

<style scoped>
.backup-card {
  border-left: 4px solid transparent;
}
.backup-card--ok {
  border-left-color: rgb(var(--v-theme-success));
}
.backup-card--failing,
.backup-card--never_succeeded {
  border-left-color: rgb(var(--v-theme-error));
}
.backup-card--overdue {
  border-left-color: rgb(var(--v-theme-warning));
}
</style>
