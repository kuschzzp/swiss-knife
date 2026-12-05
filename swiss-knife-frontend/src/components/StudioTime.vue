<script setup lang="ts">
/** 全局时间组件：统一格式、时区与语义；窄屏仅在日期和时分秒之间换行。 */
import { computed } from 'vue'
import { formatDateTime, parseDateTime } from '../shared/dateTime'
import type { DateTimeValue } from '../shared/dateTime'

const props = withDefaults(defineProps<{ value?: DateTimeValue; placeholder?: string }>(), {
  placeholder: '—',
})
const date = computed(() => parseDateTime(props.value))
const formatted = computed(() => formatDateTime(date.value, props.placeholder))
</script>

<template>
  <time v-if="date" class="studio-time" :datetime="date.toISOString()">
    <span class="studio-time-date">{{ formatted.slice(0, 10) }}</span>
    <span class="studio-time-clock">{{ formatted.slice(10) }}</span>
  </time>
  <span v-else class="studio-time">{{ placeholder }}</span>
</template>

<style scoped>
.studio-time {
  font-variant-numeric: tabular-nums;
}
.studio-time-date,
.studio-time-clock {
  white-space: nowrap;
}
</style>
