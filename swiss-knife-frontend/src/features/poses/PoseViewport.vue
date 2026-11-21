<script setup lang="ts">
import { useErrorToast } from '../../shared/useErrorToast'

/** 视口组件仅管理DOM和Three资源边界；姿态与撤销状态由父编辑器持有。 */
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { exportSizes } from './types.ts'
import type { Axis, CameraView, JointName, PoseState } from './types.ts'
const props = defineProps<{ state: PoseState; selected: JointName; editing: boolean }>()
const emit = defineEmits<{
  select: [joint: JointName]
  rotate: [joint: JointName, axis: Axis, value: number]
  camera: [value: PoseState['camera']]
  commit: []
}>()
const frame = ref<HTMLElement>(),
  host = ref<HTMLElement>(),
  frameStyle = ref({ width: '100%', height: '100%' }),
  loading = ref(true),
  error = ref('')
let viewport: ReturnType<(typeof import('./viewport.ts'))['createPoseViewport']> | undefined,
  live = true,
  version = 0
let frameObserver: ResizeObserver | undefined
/** 预览使用与导出相同的画幅比例，避免导出时悄悄改变构图裁切。 */
function fitFrame() {
  if (!frame.value) return
  const bounds = frame.value.getBoundingClientRect()
  const dimensions = exportSizes[props.state.ratio]
  const ratio = dimensions[0] / dimensions[1]
  // 隐藏、收缩和移动端切换时可能收到零尺寸；避免负尺寸污染下一次有效布局。
  const width = Math.max(0, Math.min(bounds.width - 2, (bounds.height - 2) * ratio))
  frameStyle.value = { width: `${width}px`, height: `${width / ratio}px` }
}
async function initialize() {
  const request = ++version
  loading.value = true
  error.value = ''
  viewport?.dispose()
  viewport = undefined
  try {
    const { createPoseViewport } = await import('./viewport.ts')
    if (!live || request !== version || !host.value) return
    viewport = createPoseViewport(host.value, props.state, {
      select: (joint) => emit('select', joint),
      rotate: (joint, axis, value) => emit('rotate', joint, axis, value),
      camera: (value) => emit('camera', value),
      commit: () => emit('commit'),
      error: (message) => {
        error.value = message
      },
    })
    viewport.select(props.selected, props.editing)
  } catch (cause) {
    if (live)
      error.value =
        '此浏览器暂时无法创建三维画布。请启用硬件加速或使用支持WebGL的浏览器。' +
        (cause instanceof Error ? ' ' + cause.message : '')
  } finally {
    if (live && request === version) loading.value = false
  }
}
watch(
  () => props.state,
  (value) => viewport?.update(value),
  { deep: true },
)
watch([() => props.selected, () => props.editing], () =>
  viewport?.select(props.selected, props.editing),
)
watch(() => props.state.ratio, fitFrame)
onMounted(() => {
  if (frame.value) {
    frameObserver = new ResizeObserver(fitFrame)
    frameObserver.observe(frame.value)
  }
  fitFrame()
  void initialize()
})
onUnmounted(() => {
  live = false
  version++
  frameObserver?.disconnect()
  viewport?.dispose()
})
async function exportPng() {
  if (loading.value) throw Error('三维画布正在准备，请稍后重试。')
  if (!viewport || error.value) throw Error('三维视口不可用，请先恢复画布。')
  return viewport.exportPng()
}
function setView(view: CameraView) {
  viewport?.setView(view)
}
function zoom(factor: number) {
  viewport?.zoom(factor)
}
defineExpose({ exportPng, setView, zoom })

useErrorToast(error)
</script>
<template>
  <div ref="frame" class="pose-viewport-wrap" :data-ratio="state.ratio">
    <div ref="host" class="pose-viewport" :style="frameStyle" :aria-busy="loading"></div>
    <div v-if="loading" class="pose-viewport-message" role="status">
      <span class="spinner"></span>
      <p>正在准备三维编辑器…</p>
    </div>
    <div v-else-if="error" class="pose-viewport-message">
      <button class="button secondary" type="button" @click="initialize">重新加载视口</button>
    </div>
    <div v-else class="pose-viewport-caption" aria-hidden="true">
      <span>3D</span>{{ editing ? '点选关节 · 拖动调整' : '拖动画面 · 旋转视角' }}
    </div>
  </div>
</template>
<style scoped>
.pose-viewport-wrap {
  display: grid;
  place-items: center;
  position: relative;
  width: 100%;
  height: clamp(410px, 62vh, 700px);
  min-width: 0;
  overflow: hidden;
  border: 1px solid #e2e6e8;
  border-radius: 10px;
  background: #eef1f1;
}
.pose-viewport {
  width: 100%;
  height: 100%;
  touch-action: none;
  box-shadow: 0 0 0 1px #e2e6e8;
}
.pose-viewport :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
  outline-offset: -3px;
}
.pose-viewport-message {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 16px;
  padding: 24px;
  text-align: center;
  background: #f0f3f3;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.8;
}
.pose-viewport-error p {
  max-width: 400px;
  overflow-wrap: anywhere;
}
.pose-viewport-caption {
  position: absolute;
  top: 14px;
  left: 14px;
  display: flex;
  align-items: center;
  gap: 7px;
  border: 1px solid #ffffffc9;
  background: #ffffffd9;
  border-radius: 7px;
  padding: 6px 9px;
  font-size: 12px;
  color: var(--muted);
  pointer-events: none;
}
.pose-viewport-caption span {
  color: var(--blue);
  font-size: 12px;
  font-weight: 650;
}
@media (max-width: 620px) {
  .pose-viewport-wrap {
    height: 440px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .spinner {
    animation: none;
  }
}
</style>
