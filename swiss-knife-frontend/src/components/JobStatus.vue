<script setup lang="ts">
/**
 * 任务状态的统一展示组件。状态名称复用格式化模块，图标只作视觉辅助。
 */
import { IconCheck, IconClock, IconLoader2, IconAlertCircle } from '@tabler/icons-vue'
import { statusLabels } from '../api'
import type { JobStatus } from '../api'

defineProps<{ status: JobStatus }>()
</script>

<template>
  <span class="job-status" :class="status === 'uncertain' ? 'failed' : status">
    <IconCheck v-if="status === 'succeeded'" aria-hidden="true" />
    <IconLoader2 v-else-if="status === 'running'" class="spinner" aria-hidden="true" />
    <IconClock v-else-if="status === 'queued'" aria-hidden="true" />
    <IconAlertCircle v-else aria-hidden="true" />
    {{ statusLabels[status] }}
  </span>
</template>
