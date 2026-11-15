<script setup lang="ts">
import { IconCheck, IconClock, IconLoader2, IconAlertCircle } from '@tabler/icons-vue'
import { statusLabels } from '../api'
import type { JobStatus } from '../api'

defineProps<{ status: JobStatus }>()
</script>

<template>
  <span class="job-status" :class="status">
    <IconCheck v-if="status === 'succeeded'" aria-hidden="true" />
    <IconLoader2 v-else-if="status === 'running'" class="spinner" aria-hidden="true" />
    <IconClock v-else-if="status === 'queued'" aria-hidden="true" />
    <IconAlertCircle v-else aria-hidden="true" />
    {{ statusLabels[status] }}
  </span>
</template>
