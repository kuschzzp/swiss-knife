<script setup lang="ts">
/** 任务状态分布圆环：中心数字与图例由父层 HTML 维护，读屏可见。 */
import { computed } from 'vue'
import type { AdminEchartsOption } from '../../echarts'
import { useEChart } from './useEChart'

export interface DonutSegment {
  label: string
  value: number
  color: string
}
const props = defineProps<{ segments: DonutSegment[] }>()
const option = computed<AdminEchartsOption>(() => ({
  tooltip: {
    trigger: 'item',
    formatter: '{b}：{c}（{d}%）',
    backgroundColor: '#fff',
    borderColor: '#e2e6e8',
    textStyle: { color: '#111719', fontSize: 12 },
  },
  series: [
    {
      type: 'pie',
      radius: ['58%', '78%'],
      avoidLabelOverlap: false,
      label: { show: false },
      labelLine: { show: false },
      itemStyle: { borderColor: '#fff', borderWidth: 2 },
      data: props.segments.map((segment) => ({
        name: segment.label,
        value: segment.value,
        itemStyle: { color: segment.color },
      })),
    },
  ],
}))
const { setContainer } = useEChart(option)
</script>

<template>
  <div :ref="setContainer" class="admin-donut-echarts" role="img" aria-label="任务状态分布"></div>
</template>

<style scoped>
.admin-donut-echarts {
  width: 100%;
  aspect-ratio: 1;
}
</style>
