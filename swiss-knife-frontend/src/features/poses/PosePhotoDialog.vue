<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, shallowRef } from 'vue'
import { IconAlertCircle, IconArrowRight, IconPhoto, IconUpload } from '@tabler/icons-vue'
import LibraryDialog from '../library/components/LibraryDialog.vue'
import { validateReferences } from '../generation/references.ts'
import {
  photoBodyConnections,
  photoHandConnections,
  photoReviewAreas,
  visiblePhotoPoint,
} from './photoDetection.ts'
import type { PhotoPoint, PosePhotoResponse, PosePhotoResult } from './photoDetection.ts'
import { fitPhotoHands, fitPhotoPeople } from './photoFit.ts'
import type { ScenePoseDocument, Side } from './sceneTypes.ts'

const props = defineProps<{ initialImage?: File }>()
const emit = defineEmits<{
  close: []
  apply: [scene: ScenePoseDocument, image: File, review: string[], handSides?: Side[]]
}>()

const upload = ref<HTMLInputElement>()
const file = shallowRef<File>()
const preview = ref('')
const stage = ref<'ready' | 'loading' | 'detecting'>('ready')
const error = ref('')
const dragging = ref(false)
const result = shallowRef<PosePhotoResult>()
const mode = ref<'people' | 'hands'>('people')
const people = ref<number[]>([])
const hands = ref<number[]>([])
const active = computed(() => (mode.value === 'people' ? people.value : hands.value))
const analyzing = computed(() => stage.value !== 'ready')
const photoStatus = computed(() => {
  if (stage.value === 'loading') return '正在加载本地识别模型…'
  if (stage.value === 'detecting') return '正在识别人体与手部…'
  if (!result.value) return ''
  if (result.value.people.length)
    return `识别到 ${result.value.people.length} 人，选中 ${people.value.length} 人。`
  if (result.value.hands.length)
    return `识别到 ${result.value.hands.length} 只手，选中 ${hands.value.length} 只。`
  return '未识别到可以导入的人体或手部。'
})
const candidates = computed(() => {
  if (!result.value) return []
  if (mode.value === 'people') {
    return result.value.people.map((person) => ({
      id: person.id,
      name: `人物 ${person.id}`,
      review: photoReviewAreas(person),
    }))
  }
  return result.value.hands.map((hand, index) => ({
    id: index + 1,
    name: `手势 ${index + 1}${hand.side ? ` · ${hand.side === 'left' ? '左手' : '右手'}` : ''}`,
    review: hand.score < 0.75 ? ['左右手判断'] : [],
  }))
})

type Connection = readonly [number, number]
type Overlay = {
  key: string
  active: boolean
  color: string
  points: PhotoPoint[]
  connections: readonly Connection[]
  uncertain: boolean
  label?: string
}
const colors = ['#4edffa', '#ffa976', '#b2ef82', '#edabe9', '#b0b8ff', '#fff17b']

const overlays = computed<Overlay[]>(() => {
  const data = result.value
  if (!data) return []
  if (mode.value === 'hands') {
    return data.hands.map((hand, i) => ({
      key: `hand-${i + 1}`,
      active: hands.value.includes(i + 1),
      color: colors[i % colors.length],
      points: hand.image,
      connections: photoHandConnections,
      uncertain: hand.score < 0.75,
      label: String(i + 1),
    }))
  }
  return data.people.flatMap((person, i) => {
    const base = { active: people.value.includes(person.id), color: colors[i % colors.length] }
    return [
      {
        ...base,
        key: `body-${person.id}`,
        points: person.image,
        connections: photoBodyConnections,
        uncertain: false,
        label: String(person.id),
      },
      ...(['left', 'right'] as const).flatMap((side) => {
        const hand = person.hands[side]
        return hand
          ? [
              {
                ...base,
                key: `${person.id}-${side}`,
                points: hand.image,
                connections: photoHandConnections,
                uncertain: person.uncertainHands.includes(side),
              },
            ]
          : []
      }),
    ]
  })
})

let worker: Worker | undefined

function stopWorker() {
  worker?.terminate()
  worker = undefined
}

function fail(message: string) {
  error.value = message
  stage.value = 'ready'
  stopWorker()
}

function receive({ data }: MessageEvent<PosePhotoResponse>) {
  switch (data.type) {
    case 'loading':
    case 'detecting':
      stage.value = data.type
      break
    case 'error':
      fail(data.message)
      break
    case 'result':
      result.value = data.data
      people.value = data.data.people.map(({ id }) => id)
      hands.value = data.data.hands.length ? [1] : []
      mode.value = data.data.people.length ? 'people' : 'hands'
      stage.value = 'ready'
      break
  }
}

function analyze() {
  if (!file.value) return
  if (analyzing.value) stopWorker()
  error.value = ''
  result.value = undefined
  stage.value = 'loading'
  try {
    if (!worker) {
      const task = new Worker(new URL('./posePhoto.worker.ts', import.meta.url), { type: 'module' })
      task.onmessage = (event) => {
        if (worker === task) receive(event)
      }
      task.onerror = () => {
        if (worker === task) fail('本地识别组件无法启动，请重试或换用其他浏览器。')
      }
      worker = task
    }
    worker.postMessage(file.value)
  } catch {
    fail('本地识别组件无法启动，请重试或换用其他浏览器。')
  }
}

function choose(image?: File) {
  if (!image) return
  const validation = validateReferences([{ file: image }])
  if (validation) {
    error.value = validation
    return
  }
  if (preview.value) URL.revokeObjectURL(preview.value)
  file.value = image
  preview.value = URL.createObjectURL(image)
  analyze()
}

function picked(event: Event) {
  const input = event.currentTarget as HTMLInputElement
  choose(input.files?.[0])
  input.value = ''
}

function drop(event: DragEvent) {
  dragging.value = false
  choose(event.dataTransfer?.files[0])
}

function toggle(id: number) {
  const selected = mode.value === 'people' ? people : hands
  if (selected.value.includes(id)) selected.value = selected.value.filter((item) => item !== id)
  else if (selected.value.length < 16) selected.value = [...selected.value, id]
}

function apply() {
  if (!result.value || !file.value || !active.value.length) return
  try {
    if (mode.value === 'people') {
      const { scene, notes } = fitPhotoPeople(result.value, people.value)
      emit('apply', scene, file.value, notes)
    } else {
      const { scene, notes, handSides } = fitPhotoHands(result.value, hands.value)
      emit('apply', scene, file.value, notes, handSides)
    }
  } catch {
    error.value = '识别结果无法转换为姿势，请换一张图片重试。'
  }
}

function inFrame(point?: PhotoPoint) {
  return (
    point &&
    Number.isFinite(point.x) &&
    Number.isFinite(point.y) &&
    point.x >= 0 &&
    point.x <= 1 &&
    point.y >= 0 &&
    point.y <= 1
  )
}

function pointX(point: PhotoPoint | undefined) {
  return (point?.x ?? 0.5) * (result.value?.width ?? 1)
}

function pointY(point: PhotoPoint | undefined) {
  return (point?.y ?? 0.5) * (result.value?.height ?? 1)
}

onMounted(() => choose(props.initialImage))
onUnmounted(() => {
  stopWorker()
  if (preview.value) URL.revokeObjectURL(preview.value)
})
</script>

<template>
  <LibraryDialog title="从图片提取姿势" :wide="Boolean(preview)" @close="emit('close')">
    <div class="photo-import">
      <input
        ref="upload"
        hidden
        type="file"
        accept="image/jpeg,image/png,image/webp"
        aria-label="选择姿势参考图"
        @change="picked"
      />
      <div
        v-if="!preview"
        class="photo-drop"
        :class="{ 'is-dragging': dragging }"
        @dragover.prevent="dragging = true"
        @dragleave="dragging = false"
        @drop.prevent="drop"
      >
        <IconPhoto :size="30" aria-hidden="true" />
        <strong>拖入一张人物照片</strong>
        <span>支持 PNG、JPEG、WebP，最大 10 MB</span>
        <button class="button primary" type="button" @click="upload?.click()">
          <IconUpload :size="17" />选择图片
        </button>
      </div>
      <div v-else class="photo-import-workspace" @dragover.prevent @drop.prevent="drop">
        <div class="photo-preview-panel">
          <div
            class="photo-preview"
            :style="result ? { '--photo-preview-ratio': result.width / result.height } : undefined"
          >
            <img :src="preview" alt="用于提取姿势的原图" />
            <svg
              v-if="result && overlays.length"
              class="photo-overlay"
              :viewBox="`0 0 ${result.width} ${result.height}`"
              aria-hidden="true"
            >
              <g
                v-for="overlay in overlays"
                :key="overlay.key"
                :opacity="overlay.active ? 1 : 0.25"
                :color="overlay.color"
              >
                <template v-for="[from, to] in overlay.connections" :key="`${from}-${to}`">
                  <line
                    v-if="inFrame(overlay.points[from]) && inFrame(overlay.points[to])"
                    :x1="pointX(overlay.points[from])"
                    :y1="pointY(overlay.points[from])"
                    :x2="pointX(overlay.points[to])"
                    :y2="pointY(overlay.points[to])"
                    :class="{
                      'photo-uncertain':
                        overlay.uncertain ||
                        !visiblePhotoPoint(overlay.points[from]) ||
                        !visiblePhotoPoint(overlay.points[to]),
                    }"
                  />
                </template>
                <template v-for="(landmark, index) in overlay.points" :key="index">
                  <circle
                    v-if="inFrame(landmark)"
                    :cx="pointX(landmark)"
                    :cy="pointY(landmark)"
                    :r="
                      Math.max(result.width, result.height) /
                      (overlay.label && mode === 'people' ? 200 : 260)
                    "
                    :class="{
                      'photo-uncertain': overlay.uncertain || !visiblePhotoPoint(landmark),
                    }"
                  />
                </template>
                <text
                  v-if="overlay.label"
                  :x="pointX(overlay.points[0])"
                  :y="
                    Math.max(
                      result.height * 0.07,
                      pointY(overlay.points[0]) - result.height * 0.035,
                    )
                  "
                  :font-size="Math.max(result.width, result.height) / 27"
                >
                  {{ overlay.label }}
                </text>
              </g>
            </svg>
          </div>
          <button class="button secondary" type="button" @click="upload?.click()">更换图片</button>
        </div>

        <aside class="photo-review" aria-label="姿势识别结果">
          <p v-if="photoStatus" class="photo-status" role="status">
            <span v-if="analyzing" class="photo-spinner" aria-hidden="true" />{{ photoStatus }}
          </p>
          <div
            v-if="result?.people.length && result.hands.length"
            class="photo-modes"
            role="group"
            aria-label="提取对象"
          >
            <button
              class="button secondary"
              type="button"
              :aria-pressed="mode === 'people'"
              @click="mode = 'people'"
            >
              人物
            </button>
            <button
              class="button secondary"
              type="button"
              :aria-pressed="mode === 'hands'"
              @click="mode = 'hands'"
            >
              手势
            </button>
          </div>
          <div
            v-if="candidates.length"
            class="photo-candidates"
            role="group"
            :aria-label="mode === 'people' ? '选择人物' : '选择手势'"
          >
            <button
              v-for="candidate in candidates"
              :key="candidate.id"
              class="photo-candidate"
              type="button"
              :aria-pressed="active.includes(candidate.id)"
              :disabled="active.length >= 16 && !active.includes(candidate.id)"
              @click="toggle(candidate.id)"
            >
              <span
                class="photo-candidate-dot"
                :style="{ color: colors[(candidate.id - 1) % colors.length] }"
                aria-hidden="true"
              />
              <span
                ><strong>{{ candidate.name }}</strong
                ><small v-if="candidate.review.length"
                  >待确认{{ candidate.review.join('、') }}</small
                ></span
              >
              <span class="photo-candidate-state">{{
                active.includes(candidate.id) ? '已选' : '未选'
              }}</span>
            </button>
          </div>
          <p v-if="result?.partial" class="photo-notice">
            <IconAlertCircle :size="16" />手部识别暂不可用，可以先导入人体姿势，或重试识别。
          </p>
          <p v-if="candidates.some((candidate) => candidate.review.length)" class="photo-notice">
            <IconAlertCircle :size="16" />琥珀色关键点表示待确认的部位。
          </p>
          <p v-if="result && !candidates.length && !error" class="photo-notice">
            试试人物轮廓更清晰、遮挡更少的图片。
          </p>
          <button
            v-if="error || result?.partial"
            class="button secondary"
            type="button"
            :disabled="analyzing"
            @click="analyze"
          >
            重试识别
          </button>
        </aside>
      </div>
      <p v-if="error" class="photo-error" role="alert"><IconAlertCircle :size="17" />{{ error }}</p>
      <p class="photo-privacy">识别在浏览器里完成，原图留在本地。首次使用需要下载识别模型。</p>
    </div>

    <template #footer>
      <button class="button secondary" type="button" @click="emit('close')">取消</button>
      <button
        class="button primary"
        type="button"
        :disabled="analyzing || !result || !active.length"
        @click="apply"
      >
        导入{{ active.length ? ` ${active.length} ${mode === 'people' ? '人' : '个手势'}` : '姿势'
        }}<IconArrowRight :size="17" />
      </button>
    </template>
  </LibraryDialog>
</template>

<style scoped>
.photo-import {
  display: grid;
  gap: 14px;
  padding: 22px;
}
.photo-drop {
  display: grid;
  justify-items: center;
  gap: 10px;
  padding: 42px 20px;
  border: 1px dashed var(--line);
  border-radius: 10px;
  background: var(--accent-tint);
  color: var(--ink);
  text-align: center;
}
.photo-drop.is-dragging {
  border-color: var(--accent);
}
.photo-drop > span,
.photo-privacy,
.photo-notice {
  color: var(--muted);
  font-size: 13px;
}
.photo-drop .button {
  margin-top: 8px;
}
.photo-import-workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(230px, 0.45fr);
  gap: 22px;
}
.photo-preview-panel {
  display: grid;
  justify-items: start;
  align-content: start;
  gap: 12px;
  min-width: 0;
}
.photo-preview {
  position: relative;
  width: min(100%, calc(58dvh * var(--photo-preview-ratio, 1.5)));
  overflow: hidden;
  border-radius: 8px;
  background: var(--accent-tint);
}
.photo-preview img {
  display: block;
  width: 100%;
  height: auto;
}
.photo-overlay {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  filter: drop-shadow(0 1px 1px #17282a99);
}
.photo-overlay line {
  stroke: currentcolor;
  stroke-width: 2;
  stroke-linecap: round;
  vector-effect: non-scaling-stroke;
}
.photo-overlay circle {
  fill: currentcolor;
}
.photo-overlay .photo-uncertain {
  color: #ffcf79;
  stroke-dasharray: 4 3;
}
.photo-overlay text {
  fill: currentcolor;
  stroke: #1d2c37;
  stroke-width: 1;
  vector-effect: non-scaling-stroke;
  paint-order: stroke;
  text-anchor: middle;
  font-weight: 750;
}
.photo-review,
.photo-candidates {
  display: grid;
  align-content: start;
  gap: 8px;
  min-width: 0;
}
.photo-review {
  gap: 12px;
}
.photo-review > button {
  justify-self: start;
}
.photo-modes {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.photo-modes button[aria-pressed='true'] {
  border-color: var(--accent);
  background: var(--accent-tint);
}
.photo-candidate {
  display: grid;
  grid-template-columns: 12px minmax(0, 1fr) auto;
  align-items: center;
  gap: 9px;
  min-height: 46px;
  padding: 9px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
  color: var(--ink);
  text-align: left;
}
.photo-candidate[aria-pressed='true'] {
  border-color: var(--accent);
  background: var(--accent-tint);
}
.photo-candidate small {
  display: block;
  margin-top: 4px;
  color: var(--muted);
  font-size: 12px;
}
.photo-candidate-dot {
  width: 10px;
  height: 10px;
  border: 1px solid #1d2c37;
  border-radius: 50%;
  background: currentcolor;
}
.photo-candidate-state {
  color: var(--accent);
  font-size: 12px;
}
.photo-status,
.photo-notice,
.photo-error,
.photo-privacy {
  display: flex;
  align-items: start;
  gap: 6px;
  margin: 0;
  line-height: 1.55;
}
.photo-status {
  font-size: 14px;
}
.photo-notice svg,
.photo-error svg {
  flex: 0 0 auto;
  margin-top: 2px;
}
.photo-error {
  color: #8d2a22;
  font-size: 13px;
}
.photo-spinner {
  width: 14px;
  height: 14px;
  margin-top: 4px;
  border: 2px solid var(--line);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: pose-photo-spin 850ms linear infinite;
}
@keyframes pose-photo-spin {
  to {
    transform: rotate(1turn);
  }
}
@media (max-width: 680px) {
  .photo-import {
    padding: 16px;
  }
  .photo-import-workspace {
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
  }
  .photo-preview {
    width: min(100%, calc(47dvh * var(--photo-preview-ratio, 1.5)));
  }
}
@media (prefers-reduced-motion: reduce) {
  .photo-spinner {
    animation: none;
  }
}
</style>
