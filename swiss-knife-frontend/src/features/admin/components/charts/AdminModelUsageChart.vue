<script setup lang="ts">
/** 模型用量横向条形图：模型名截断防溢出，行数决定高度。 */
import { computed } from 'vue'
import type { AdminEchartsOption } from '../../echarts'
import { useEChart } from './useEChart'

const props = defineProps<{ usage: { model: string; count: number }[] }>()
const height = computed(() => `${Math.max(3, props.usage.length) * 34 + 20}px`)
const option = computed<AdminEchartsOption>(() => ({
  grid: { left: 8, right: 34, top: 8, bottom: 8, containLabel: true },
  tooltip: {
    trigger: 'axis',
    axisPointer: { type: 'shadow' },
    backgroundColor: '#fff',
    borderColor: '#e2e6e8',
    textStyle: { color: '#111719', fontSize: 12 },
  },
  xAxis: {
    type: 'value',
    minInterval: 1,
    axisLabel: { color: '#929b9f', fontSize: 11 },
    splitLine: { lineStyle: { color: '#edf1f2' } },
  },
  yAxis: {
    type: 'category',
    inverse: true,
    data: props.usage.map((item) => item.model),
    axisTick: { show: false },
    axisLine: { show: false },
    axisLabel: { color: '#5f6a6f', fontSize: 12, width: 150, overflow: 'truncate' },
  },
  series: [
    {
      type: 'bar',
      data: props.usage.map((item) => item.count),
      barWidth: 10,
      itemStyle: { color: '#547e8c', borderRadius: 3 },
    },
  ],
}))
const { setContainer } = useEChart(option)
</script>

<template>
  <div
    :ref="setContainer"
    class="admin-model-echarts"
    :style="{ height }"
    role="img"
    aria-label="近七天各模型任务数"
  ></div>
</template>

<style scoped>
.admin-model-echarts {
  width: 100%;
  min-height: 120px;
}
</style>
