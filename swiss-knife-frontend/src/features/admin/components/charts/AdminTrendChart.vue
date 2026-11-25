<script setup lang="ts">
/** 近七天生成趋势：成功折线（含渐变面积）与失败柱状，ECharts 内置悬浮提示。 */
import { computed } from 'vue'
import type { AdminTrend } from '../../types'
import { echarts } from '../../echarts'
import type { AdminEchartsOption } from '../../echarts'
import { useEChart } from './useEChart'

const props = defineProps<{ trend: AdminTrend[] }>()
const option = computed<AdminEchartsOption>(() => ({
  grid: { left: 38, right: 14, top: 24, bottom: 28 },
  tooltip: {
    trigger: 'axis',
    backgroundColor: '#fff',
    borderColor: '#e2e6e8',
    textStyle: { color: '#111719', fontSize: 12 },
  },
  xAxis: {
    type: 'category',
    data: props.trend.map((day) => day.label),
    axisLine: { lineStyle: { color: '#e2e6e8' } },
    axisTick: { show: false },
    axisLabel: { color: '#929b9f', fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    minInterval: 1,
    axisLabel: { color: '#929b9f', fontSize: 11 },
    splitLine: { lineStyle: { color: '#e8eded', type: 'dashed' } },
  },
  series: [
    {
      name: '成功任务',
      type: 'line',
      data: props.trend.map((day) => day.succeeded),
      color: '#275565',
      lineStyle: { width: 3 },
      symbol: 'circle',
      symbolSize: 8,
      itemStyle: { color: '#fff', borderColor: '#275565', borderWidth: 2 },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(39, 85, 101, 0.12)' },
          { offset: 1, color: 'rgba(39, 85, 101, 0.01)' },
        ]),
      },
      z: 3,
    },
    {
      name: '失败任务',
      type: 'bar',
      data: props.trend.map((day) => day.failed),
      barWidth: 14,
      itemStyle: { color: '#bc7d7d', opacity: 0.68, borderRadius: 4 },
      z: 2,
    },
  ],
}))
const { setContainer } = useEChart(option)
</script>

<template>
  <div
    :ref="setContainer"
    class="admin-trend-echarts"
    role="img"
    aria-label="近七天成功与失败任务趋势"
  ></div>
</template>

<style scoped>
.admin-trend-echarts {
  width: 100%;
  height: 232px;
}
</style>
