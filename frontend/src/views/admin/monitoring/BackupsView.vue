<template>
  <div>
    <v-toolbar flat color="transparent">
      <v-toolbar-title>{{ $gettext('Backups') }}</v-toolbar-title>
    </v-toolbar>
    <BackupSummary />
    <BackupRunsList />
  </div>
</template>

<script setup lang="js">
import BackupSummary from '@/components/admin/backups/BackupSummary.vue'
import BackupRunsList from '@/components/admin/backups/BackupRunsList.vue'
</script>
