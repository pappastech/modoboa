<template>
  <v-row class="mt-2">
    <v-col
      v-if="!loading && summary && summary.state === 'never_ran'"
      cols="12"
    >
      <v-alert type="info" variant="tonal">
        {{
          $gettext(
            'The training batch has not reported yet. Reports appear here once it has run on this server.'
          )
        }}
      </v-alert>
    </v-col>
    <v-col v-if="summary && summary.last_run" cols="12" md="4">
      <v-card :class="`bayes-card bayes-card--${summary.state}`">
        <v-card-title class="d-flex align-center">
          <span>{{ $gettext('Status') }}</span>
          <v-spacer />
          <v-chip :color="stateColor(summary.state)" size="small" label>
            {{ stateLabel(summary.state) }}
          </v-chip>
        </v-card-title>
        <v-card-text>
          <div>
            <span class="text-medium-emphasis">{{
              $gettext('Last run')
            }}</span>:
            <strong>{{ $date(summary.last_run.started) }}</strong>
            ({{ modeLabel(summary.last_run.mode) }})
          </div>
          <div v-if="summary.state === 'dry_run'" class="text-medium-emphasis">
            {{ $gettext('Dry run: nothing is learned yet.') }}
          </div>
          <div v-if="summary.last_run.status === 'failed'" class="text-error">
            {{ summary.last_run.message }}
          </div>
          <div>
            <span class="text-medium-emphasis">{{
              $gettext('Last learning run')
            }}</span>:
            <strong v-if="summary.last_live_run">{{
              $date(summary.last_live_run.started)
            }}</strong>
            <strong v-else>{{ $gettext('never') }}</strong>
          </div>
        </v-card-text>
      </v-card>
    </v-col>
    <v-col v-if="summary && summary.last_run" cols="12" md="4">
      <v-card>
        <v-card-title>{{ $gettext('Last run') }}</v-card-title>
        <v-card-text>
          <div>
            <span class="text-medium-emphasis">{{
              $gettext('Spam found (missed by the filter)')
            }}</span>:
            {{ summary.last_run.spam_candidates }}
            <span class="text-medium-emphasis">
              → {{ $gettext('learned') }} {{ summary.last_run.spam_learned }}
            </span>
          </div>
          <div>
            <span class="text-medium-emphasis">{{
              $gettext('Ham found (wrongly flagged)')
            }}</span>:
            {{ summary.last_run.ham_candidates }}
            <span class="text-medium-emphasis">
              → {{ $gettext('learned') }} {{ summary.last_run.ham_learned }}
            </span>
          </div>
        </v-card-text>
      </v-card>
    </v-col>
    <v-col v-if="summary && summary.last_run" cols="12" md="4">
      <v-card>
        <v-card-title>{{ $gettext('Bayes database') }}</v-card-title>
        <v-card-text v-if="dbRun">
          <div>
            <span class="text-medium-emphasis">{{
              $gettext('Spam messages')
            }}</span>: {{ dbRun.spam_after }}
          </div>
          <div>
            <span class="text-medium-emphasis">{{
              $gettext('Ham messages')
            }}</span>: {{ dbRun.ham_after }}
          </div>
          <div>
            <span class="text-medium-emphasis">{{ $gettext('Tokens') }}</span>:
            {{ dbRun.tokens_after }}
          </div>
        </v-card-text>
        <v-card-text v-else>{{ $gettext('Not available') }}</v-card-text>
      </v-card>
    </v-col>
  </v-row>
</template>

<script setup lang="js">
import { computed, ref } from 'vue'
import { useGettext } from 'vue3-gettext'
import bayesApi from '@/api/bayes'

const { $gettext } = useGettext()
const loading = ref(true)
const summary = ref(null)

const stateLabels = {
  ok: $gettext('OK'),
  dry_run: $gettext('Dry run'),
  failing: $gettext('Failing'),
  overdue: $gettext('Overdue'),
  never_ran: $gettext('Never ran'),
}
const stateColors = {
  ok: 'success',
  dry_run: 'info',
  failing: 'error',
  overdue: 'warning',
  never_ran: 'grey',
}
const modeLabel = (mode) =>
  mode === 'live' ? $gettext('learning') : $gettext('dry run')
const stateLabel = (state) => stateLabels[state] || state
const stateColor = (state) => stateColors[state] || 'grey'

// Database counters of the last run that could read them.
const dbRun = computed(() => {
  const run = summary.value && summary.value.last_run
  return run && run.tokens_after != null ? run : null
})

bayesApi
  .getSummary()
  .then((response) => {
    summary.value = response.data
  })
  .finally(() => {
    loading.value = false
  })
</script>

<style scoped>
.bayes-card {
  border-left: 4px solid transparent;
}
.bayes-card--ok {
  border-left-color: rgb(var(--v-theme-success));
}
.bayes-card--dry_run {
  border-left-color: rgb(var(--v-theme-info));
}
.bayes-card--failing {
  border-left-color: rgb(var(--v-theme-error));
}
.bayes-card--overdue {
  border-left-color: rgb(var(--v-theme-warning));
}
</style>
