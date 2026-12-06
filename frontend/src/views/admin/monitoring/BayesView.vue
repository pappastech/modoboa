<template>
  <div>
    <v-toolbar flat color="transparent">
      <v-toolbar-title>{{ $gettext('Bayes training') }}</v-toolbar-title>
    </v-toolbar>
    <BayesSummary />
    <BayesSources />
    <BayesRunsList />
  </div>
</template>

<script setup lang="js">
import BayesSummary from '@/components/admin/bayes/BayesSummary.vue'
import BayesSources from '@/components/admin/bayes/BayesSources.vue'
import BayesRunsList from '@/components/admin/bayes/BayesRunsList.vue'
</script>
