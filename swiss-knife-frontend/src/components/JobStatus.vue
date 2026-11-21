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

<style scoped>
.job-status {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 26px;
  padding: 3px 8px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 550;
  line-height: 1.4;
  white-space: nowrap;
}
.job-status svg {
  width: 14px;
  height: 14px;
}
.job-status.succeeded {
  color: var(--success);
  background: color-mix(in srgb, var(--success) 9%, var(--white));
}
.job-status.running,
.job-status.queued {
  color: var(--accent);
  background: var(--accent-tint);
}
.job-status.failed {
  color: var(--danger);
  background: color-mix(in srgb, var(--danger) 7%, var(--white));
}
</style>
