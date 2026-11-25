/**
 * 图表组件共用生命周期：挂载初始化、数据变化整量更新、卸载释放。
 * ResizeObserver 跟随容器尺寸（弹窗、分栏、窗口缩放）重绘。
 */
import { onMounted, onUnmounted, ref, watch } from 'vue'
import type { Ref } from 'vue'
import { echarts } from '../../echarts'
import type { AdminEchartsOption } from '../../echarts'

export function useEChart(option: Ref<AdminEchartsOption>) {
  const container = ref<HTMLElement>()
  /** 函数ref明确接收模板容器，避免字符串ref在类型检查中被判为未使用。 */
  function setContainer(element: unknown) {
    container.value = (element as HTMLElement | null) || undefined
  }
  let chart: echarts.ECharts | undefined
  let observer: ResizeObserver | undefined
  onMounted(() => {
    if (!container.value) return
    chart = echarts.init(container.value)
    chart.setOption(option.value)
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(container.value)
  })
  watch(option, (value) => chart?.setOption(value, { notMerge: true }))
  onUnmounted(() => {
    observer?.disconnect()
    observer = undefined
    chart?.dispose()
    chart = undefined
  })
  return { setContainer }
}
