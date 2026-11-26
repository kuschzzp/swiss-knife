<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import type { SceneBalance } from './sceneKinematics.ts'
import type { ScenePoseDocument, Side } from './sceneTypes.ts'
import type { SceneSelection, SceneTool, SceneView, createSceneViewport } from './sceneViewport.ts'
import { exportSizes } from './types.ts'

const props = defineProps<{
  state: ScenePoseDocument
  selection: SceneSelection | null
  tool: SceneTool
  balance?: SceneBalance
  group?: readonly string[]
}>()
const emit = defineEmits<{
  select: [selection: SceneSelection]
  change: [state: ScenePoseDocument]
  commit: []
}>()

const frame = ref<HTMLElement>()
const host = ref<HTMLElement>()
const frameStyle = ref({ width: '100%', height: '100%' })
const loading = ref(true)
const error = ref('')
let viewport: ReturnType<typeof createSceneViewport> | undefined
let observer: ResizeObserver | undefined
let generation = 0

function fitFrame() {
  if (!frame.value) return
  const bounds = frame.value.getBoundingClientRect()
  const [width, height] = exportSizes[props.state.ratio]
  const ratio = width / height
  const size = Math.max(0, Math.min(bounds.width, bounds.height * ratio))
  frameStyle.value = { width: `${size}px`, height: `${size / ratio}px` }
}

function updateInteraction() {
  viewport?.setInteraction({
    selection: props.selection,
    tool: props.tool,
    balance: props.balance,
    group: props.group,
  })
}

async function initialize() {
  const request = ++generation
  viewport?.dispose()
  viewport = undefined
  loading.value = true
  error.value = ''
  try {
    const module = await import('./sceneViewport.ts')
    if (request !== generation || !host.value) return
    viewport = module.createSceneViewport(host.value, props.state, {
      select: (selection) => emit('select', selection),
      change: (state) => emit('change', state),
      commit: () => emit('commit'),
      error: (message) => {
        error.value = message
      },
    })
    updateInteraction()
  } catch {
    if (request === generation)
      error.value = '无法创建三维画布，请确认浏览器支持 WebGL 并启用了硬件加速。'
  } finally {
    if (request === generation) loading.value = false
  }
}

watch(
  () => props.state,
  (state) => viewport?.update(state),
)
watch(() => props.state.ratio, fitFrame)
watch(
  [() => props.selection, () => props.tool, () => props.balance, () => props.group],
  updateInteraction,
)

onMounted(() => {
  observer = new ResizeObserver(fitFrame)
  if (frame.value) observer.observe(frame.value)
  fitFrame()
  void initialize()
})
onUnmounted(() => {
  generation++
  observer?.disconnect()
  viewport?.dispose()
})

async function exportPng() {
  const { exportScenePng } = await import('./sceneViewport.ts')
  return exportScenePng(props.state)
}

defineExpose({
  exportPng,
  setView: (view: SceneView) => viewport?.setView(view),
  zoom: (factor: number) => viewport?.zoom(factor),
  focusHand: (figureId: string, side: Side) => viewport?.focusHand(figureId, side),
})
</script>

<template>
  <div ref="frame" class="scene-viewport-frame">
    <div ref="host" class="scene-viewport-canvas" :style="frameStyle" :aria-busy="loading"></div>
    <div v-if="loading" class="scene-viewport-status" role="status">
      <span class="spinner"></span>
      <p>正在准备三维画布…</p>
    </div>
    <div v-else-if="error" class="scene-viewport-status" role="status">
      <p>{{ error }}</p>
      <button class="button secondary" type="button" @click="initialize">重新加载画布</button>
    </div>
  </div>
</template>

<style scoped>
.scene-viewport-frame {
  position: relative;
  display: grid;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 280px;
  place-items: center;
  overflow: clip;
  background: var(--soft, #edf0f1);
}
.scene-viewport-canvas {
  touch-action: none;
  box-shadow: 0 0 0 1px var(--line, #e1e6e8);
}
.scene-viewport-canvas :deep(canvas) {
  display: block;
  width: 100%;
  height: 100%;
  outline-offset: -3px;
}
.scene-viewport-status {
  position: absolute;
  inset: 0;
  display: grid;
  gap: 12px;
  place-content: center;
  justify-items: center;
  padding: 20px;
  color: var(--muted);
  text-align: center;
  background: var(--soft, #edf0f1);
}
.scene-viewport-status p {
  margin: 0;
}
</style>
