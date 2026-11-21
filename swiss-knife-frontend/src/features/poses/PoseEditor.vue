<script setup lang="ts">
import { useErrorToast, useInfoToast } from '../../shared/useErrorToast'

/** 三维姿势工作区：预设、精确关节角度、镜像、构图、撤销和安全导入导出。 */
import { computed, onUnmounted, reactive, ref } from 'vue'
import {
  IconArrowBackUp,
  IconArrowForwardUp,
  IconRefresh,
  IconArrowsHorizontal,
  IconDownload,
  IconUpload,
  IconPlus,
  IconMinus,
  IconRotate3d,
  IconHandMove,
} from '@tabler/icons-vue'
import StudioCheck from '../../components/StudioCheck.vue'
import StudioSelect from '../../components/StudioSelect.vue'
import PoseViewport from './PoseViewport.vue'
import PoseThumbnail from './PoseThumbnail.vue'
import {
  createPoseState,
  clampRotation,
  jointLimits,
  mirrorPose,
  parsePoseDocument,
  poseDescription,
  posePresets,
} from './poses.ts'
import { createPoseHistory } from './history.ts'
import { createPoseExport } from './render.ts'
import { jointNames, jointLabels, viewLabels, exportSizes } from './types.ts'
import type { Axis, CameraView, JointName, PoseState } from './types.ts'
const props = withDefaults(
  defineProps<{ studio?: boolean; initialState?: PoseState; compact?: boolean }>(),
  { studio: false, compact: false },
)
// 小屏仅切换辅助面板；保留同一个视口实例，放大或切换时不重建相机和撤销栈。
const panel = ref<'presets' | 'joints' | 'composition'>('joints')
const initial = props.initialState
  ? (JSON.parse(JSON.stringify(props.initialState)) as PoseState)
  : createPoseState()
const state = reactive(JSON.parse(JSON.stringify(initial)) as PoseState),
  viewport = ref<InstanceType<typeof PoseViewport>>(),
  selected = ref<JointName>('leftShoulder'),
  editing = ref(false),
  category = ref(''),
  error = ref(''),
  notice = ref(''),
  upload = ref<HTMLInputElement>()
const history = createPoseHistory(state),
  revision = ref(0),
  urls = new Set<string>(),
  timers = new Set<ReturnType<typeof setTimeout>>()
const canUndo = computed(() => {
    void revision.value
    return history.canUndo
  }),
  canRedo = computed(() => {
    void revision.value
    return history.canRedo
  })
const shown = computed(() =>
  posePresets.filter((p) => !category.value || p.category === category.value),
)
const presetStates = new Map(posePresets.map((preset) => [preset.id, createPoseState(preset.id)]))
const categories = ['', '站姿', '坐跪', '手臂', '动态', '伸展']
const axes: { id: Axis; label: string; hint: string }[] = [
  { id: 'x', label: '前后弯曲', hint: 'X' },
  { id: 'y', label: '左右扭转', hint: 'Y' },
  { id: 'z', label: '侧向摆动', hint: 'Z' },
]
const description = computed(() => poseDescription(state)),
  currentName = computed(() => state.name),
  dimensions = computed(() => exportSizes[state.ratio])
function commit() {
  history.commit(state)
  revision.value++
}
function applySnapshot(value: PoseState) {
  Object.assign(state, value)
  error.value = ''
  notice.value = ''
}
function choosePreset(id: string) {
  const value = createPoseState(id)
  Object.assign(value, {
    background: state.background,
    skeleton: state.skeleton,
    grid: state.grid,
    ratio: state.ratio,
    camera: JSON.parse(JSON.stringify(state.camera)),
  })
  applySnapshot(value)
  commit()
  panel.value = 'joints'
}
function undo() {
  const value = history.undo()
  if (value) applySnapshot(value)
  revision.value++
}
function redo() {
  const value = history.redo()
  if (value) applySnapshot(value)
  revision.value++
}
function reset() {
  applySnapshot(JSON.parse(JSON.stringify(initial)))
  commit()
}
function mirror() {
  applySnapshot(mirrorPose(JSON.parse(JSON.stringify(state))))
  commit()
}
function selectJoint(value: string | number) {
  if (jointNames.includes(value as JointName)) {
    selected.value = value as JointName
    editing.value = true
    panel.value = 'joints'
  }
}
function rotate(joint: JointName, axis: Axis, value: number) {
  state.rotations[joint][axis] = clampRotation(joint, axis, value)
}
function inputRotation(axis: Axis, event: Event) {
  rotate(selected.value, axis, Number((event.target as HTMLInputElement).value))
}
function camera(value: PoseState['camera']) {
  state.camera = value
}
function setView(view: CameraView) {
  viewport.value?.setView(view)
}
function resetJoint() {
  state.rotations[selected.value] = { x: 0, y: 0, z: 0 }
  commit()
}
/** JSON下载与PNG生成分开，保存的是可再次编辑的关节角度和相机快照。 */
function downloadDocument() {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(state, null, 2)], { type: 'application/json' }),
  )
  urls.add(url)
  const a = document.createElement('a')
  a.href = url
  a.download = `依墨-三维姿势-${state.presetId}.json`
  a.click()
  const timer = setTimeout(() => {
    URL.revokeObjectURL(url)
    urls.delete(url)
    timers.delete(timer)
  }, 1000)
  timers.add(timer)
  notice.value = '姿势文件已导出，可在这里重新导入继续编辑。'
}
async function importDocument(event: Event) {
  const input = event.target as HTMLInputElement,
    file = input.files?.[0]
  input.value = ''
  if (!file) return
  error.value = ''
  try {
    if (file.size > 64000) throw Error('姿势文件不能超过64KB。')
    const value = parsePoseDocument(await file.text())
    applySnapshot(value)
    commit()
    notice.value = '已导入三维姿势。'
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '姿势文件读取失败。'
  }
}
function keyboard(event: KeyboardEvent) {
  const target = event.target as HTMLElement
  if (target.matches('input,textarea')) return
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'z') {
    event.preventDefault()
    if (event.shiftKey) redo()
    else undo()
  }
}
async function createFile() {
  if (!viewport.value) throw Error('请等待三维画布准备完成。')
  const snapshot = JSON.parse(JSON.stringify(state)) as PoseState
  return createPoseExport(await viewport.value.exportPng(), snapshot)
}
function getSnapshot(): PoseState {
  return JSON.parse(JSON.stringify(state)) as PoseState
}
onUnmounted(() => {
  timers.forEach(clearTimeout)
  urls.forEach((url) => URL.revokeObjectURL(url))
})
defineExpose({ createFile, getSnapshot, description, currentName })

useErrorToast(error)
useInfoToast(notice)
</script>
<template>
  <div
    class="pose-editor"
    :class="{ 'pose-editor-studio': studio, 'pose-editor-compact': compact }"
    :data-panel="panel"
    @keydown="keyboard"
  >
    <div class="pose-editor-toolbar">
      <div class="pose-mode-switch" role="group" aria-label="三维操作模式">
        <button type="button" :aria-pressed="!editing" @click="editing = false">
          <IconRotate3d />旋转视角</button
        ><button type="button" :aria-pressed="editing" @click="editing = true">
          <IconHandMove />编辑关节
        </button>
      </div>
      <div class="pose-history-tools">
        <button
          class="icon-button"
          type="button"
          aria-label="撤销姿势修改"
          :disabled="!canUndo"
          @click="undo"
        >
          <IconArrowBackUp /></button
        ><button
          class="icon-button"
          type="button"
          aria-label="重做姿势修改"
          :disabled="!canRedo"
          @click="redo"
        >
          <IconArrowForwardUp /></button
        ><span></span
        ><button class="icon-button" type="button" aria-label="镜像当前姿势" @click="mirror">
          <IconArrowsHorizontal /></button
        ><button class="icon-button" type="button" aria-label="重置当前姿势" @click="reset">
          <IconRefresh />
        </button>
      </div>
      <div class="pose-document-tools">
        <button class="text-button" type="button" @click="upload?.click()">
          <IconUpload />导入姿势</button
        ><button class="text-button" type="button" @click="downloadDocument">
          <IconDownload />保存姿势文件</button
        ><input
          ref="upload"
          class="file-input"
          type="file"
          accept="application/json,.json"
          aria-label="导入三维姿势JSON"
          @change="importDocument"
        />
      </div>
    </div>
    <div v-if="studio" class="pose-workspace-tools" role="group" aria-label="姿势编辑辅助面板">
      <button type="button" :aria-pressed="panel === 'presets'" @click="panel = 'presets'">
        动作库 · {{ posePresets.length }}
      </button>
      <button type="button" :aria-pressed="panel === 'joints'" @click="panel = 'joints'">
        关节调整
      </button>
      <button type="button" :aria-pressed="panel === 'composition'" @click="panel = 'composition'">
        构图与导出
      </button>
    </div>
    <div class="pose-editor-layout">
      <aside v-if="!compact" class="pose-presets" aria-label="三维姿势预设">
        <div class="pose-section-heading">
          <h2>动作库</h2>
          <span>{{ posePresets.length }} 个预设</span>
        </div>
        <nav class="pose-category-tabs" aria-label="姿势分类">
          <button
            v-for="item in categories"
            :key="item"
            type="button"
            :aria-pressed="category === item"
            @click="category = item"
          >
            {{ item || '全部' }}
          </button>
        </nav>
        <div class="pose-preset-grid">
          <button
            v-for="preset in shown"
            :key="preset.id"
            type="button"
            class="pose-preset"
            :aria-pressed="state.presetId === preset.id"
            @click="choosePreset(preset.id)"
          >
            <PoseThumbnail
              class="pose-preset-image"
              :state="presetStates.get(preset.id)"
              :name="preset.name"
            /><span
              ><strong>{{ preset.name }}</strong
              ><small>{{ preset.category }}</small></span
            ><span class="pose-preset-dot"></span>
          </button>
        </div>
      </aside>
      <section class="pose-preview-panel" aria-label="三维姿势编辑画布">
        <div class="pose-preview-heading">
          <label class="pose-name-field"
            ><span>姿势名称</span
            ><input v-model="state.name" maxlength="80" aria-label="姿势名称" @change="commit"
          /></label>
          <span>实时三维 · 固定骨长</span>
        </div>
        <PoseViewport
          ref="viewport"
          :state="state"
          :selected="selected"
          :editing="editing"
          @select="selectJoint"
          @rotate="rotate"
          @camera="camera"
          @commit="commit"
        />
        <div class="pose-camera-tools">
          <div role="group" aria-label="快捷观察视角">
            <button v-for="(label, id) in viewLabels" :key="id" type="button" @click="setView(id)">
              {{ label }}
            </button>
          </div>
          <div>
            <button
              class="icon-button"
              type="button"
              aria-label="拉近视角"
              @click="viewport?.zoom(0.85)"
            >
              <IconPlus /></button
            ><button
              class="icon-button"
              type="button"
              aria-label="拉远视角"
              @click="viewport?.zoom(1.15)"
            >
              <IconMinus />
            </button>
          </div>
        </div>
        <p class="pose-interaction-hint">
          {{
            editing
              ? '点选身体部位后拖动调整角度；按住 Shift 拖动侧摆。方向键可精细调整。'
              : '鼠标拖动旋转，滚轮缩放，右键平移；触屏单指旋转、双指缩放和平移。'
          }}
        </p>
      </section>
      <aside class="pose-controls" aria-label="姿势与画面设置">
        <div class="pose-joint-settings">
          <div class="pose-section-heading">
            <h2>关节调整</h2>
            <button class="text-button" type="button" @click="resetJoint">复位关节</button>
          </div>
          <StudioSelect
            :model-value="selected"
            :options="jointNames.map((value) => ({ value, label: jointLabels[value] }))"
            label="选择要调整的关节"
            @update:model-value="selectJoint"
          />
          <div class="pose-angle-controls">
            <label v-for="axis in axes" :key="axis.id" class="pose-slider"
              ><span
                ><i :data-axis="axis.id">{{ axis.hint }}</i
                >{{ axis.label
                }}<strong>{{ Math.round(state.rotations[selected][axis.id]) }}°</strong></span
              ><input
                type="range"
                :min="jointLimits(selected, axis.id)[0]"
                :max="jointLimits(selected, axis.id)[1]"
                step="1"
                :value="state.rotations[selected][axis.id]"
                :aria-label="jointLabels[selected] + axis.label"
                @input="inputRotation(axis.id, $event)"
                @change="commit"
            /></label>
          </div>
        </div>
        <div class="pose-composition-settings">
          <div class="pose-section-heading pose-divider">
            <h2>构图与导出</h2>
            <span>{{ dimensions[0] }} × {{ dimensions[1] }}</span>
          </div>
          <StudioSelect
            v-model="state.ratio"
            :options="[
              { value: 'portrait', label: '竖幅 · 3:4' },
              { value: 'square', label: '方形 · 1:1' },
              { value: 'landscape', label: '横幅 · 4:3' },
            ]"
            label="导出画面比例"
            @update:model-value="commit"
          /><StudioSelect
            v-model="state.background"
            :options="[
              { value: 'paper', label: '浅灰背景' },
              { value: 'white', label: '纯白背景' },
              { value: 'dark', label: '深色背景' },
            ]"
            label="画布背景"
            @update:model-value="commit"
          /><label class="pose-slider"
            ><span
              >人物高度<strong>{{ state.height.toFixed(2) }} m</strong></span
            ><input
              v-model.number="state.height"
              type="range"
              min=".15"
              max="1.5"
              step=".01"
              aria-label="人物离地高度"
              @change="commit" /></label
          ><label class="pose-slider"
            ><span
              >身体朝向<strong>{{ state.yaw }}°</strong></span
            ><input
              v-model.number="state.yaw"
              type="range"
              min="-180"
              max="180"
              step="1"
              aria-label="身体整体朝向"
              @change="commit" /></label
          ><label class="pose-slider"
            ><span
              >人物大小<strong>{{ Math.round(state.bodyScale * 100) }}%</strong></span
            ><input
              v-model.number="state.bodyScale"
              type="range"
              min=".65"
              max="1.25"
              step=".01"
              aria-label="人物整体大小"
              @change="commit"
          /></label>
          <div class="pose-display-options">
            <StudioCheck v-model="state.skeleton" @update:model-value="commit">彩色骨架</StudioCheck
            ><StudioCheck v-model="state.grid" @update:model-value="commit">地面网格</StudioCheck>
          </div>
          <StudioSelect
            v-model="state.prop"
            :options="[
              { value: 'none', label: '不添加辅助物' },
              { value: 'chair', label: '坐姿辅助椅' },
            ]"
            label="场景辅助物"
            @update:model-value="commit"
          />
          <p class="pose-control-note">导出的PNG只保留人偶、背景与所选辅助物，不包含编辑关节点。</p>
        </div>
      </aside>
    </div>
  </div>
</template>
<style scoped>
.pose-editor {
  display: grid;
  gap: 20px;
  min-width: 0;
}
.pose-joint-settings,
.pose-composition-settings {
  display: contents;
}
.pose-workspace-tools {
  display: none;
}
.pose-editor-toolbar {
  display: flex;
  gap: 14px;
  align-items: center;
  flex-wrap: wrap;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--line);
}
.pose-mode-switch {
  display: flex;
  padding: 3px;
  border-radius: 10px;
  background: #f0f3f3;
  gap: 2px;
}
.pose-mode-switch button {
  display: flex;
  align-items: center;
  gap: 7px;
  min-height: 34px;
  padding: 7px 11px;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--muted);
  font-size: 13px;
}
.pose-mode-switch button[aria-pressed='true'] {
  color: var(--blue);
  background: white;
  box-shadow: 0 1px 4px #1117190a;
}
.pose-history-tools {
  display: flex;
  align-items: center;
  gap: 3px;
}
.pose-history-tools > span {
  height: 18px;
  width: 1px;
  background: var(--line);
  margin: 0 4px;
}
.pose-document-tools {
  display: flex;
  align-items: center;
  gap: 13px;
  margin-left: auto;
}
.pose-document-tools .text-button {
  font-size: 12px;
  color: var(--muted);
}
.pose-editor-layout {
  display: grid;
  grid-template-columns: 163px minmax(0, 1fr) 208px;
  gap: 20px;
  min-width: 0;
}
.pose-presets,
.pose-preview-panel,
.pose-controls {
  min-width: 0;
}
.pose-section-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 7px;
  margin-bottom: 12px;
}
.pose-section-heading h2 {
  font-size: 14px;
  font-weight: 650;
}
.pose-section-heading > span {
  font-size: 11px;
  color: var(--muted);
}
.pose-section-heading .text-button {
  font-size: 11px;
}
.pose-category-tabs {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.pose-category-tabs button {
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--muted);
  font-size: 12px;
  padding: 5px 7px;
}
.pose-category-tabs button[aria-pressed='true'] {
  color: var(--blue);
  background: var(--blue-tint);
}
.pose-preset-grid {
  display: grid;
  gap: 7px;
  max-height: 690px;
  overflow: auto;
  padding: 2px 3px 3px;
}
.pose-preset {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 52px;
  padding: 9px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: white;
  text-align: left;
  color: #58686c;
}
.pose-preset:hover {
  border-color: #b8cdce;
}
.pose-preset[aria-pressed='true'] {
  border-color: #7b9c9f;
  background: #eaf0f0;
  color: var(--blue);
}
.pose-preset-number {
  display: grid;
  place-items: center;
  background: #f0f3f3;
  width: 27px;
  height: 31px;
  border-radius: 6px;
  font-size: 12px;
  color: var(--muted);
  flex: none;
}
.pose-preset-image {
  width: 36px;
  flex: none;
  border-radius: 5px;
}
.pose-name-field {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 9px;
}
.pose-name-field > span {
  flex: none;
  font-size: 12px;
  color: var(--muted);
}
.pose-name-field input {
  min-width: 0;
  width: 150px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: white;
  color: var(--ink);
  padding: 7px 8px;
  font-size: 14px;
}
.pose-preset > span:nth-child(2) {
  display: grid;
  gap: 4px;
  flex: 1;
}
.pose-preset strong {
  font-size: 13px;
  font-weight: 550;
}
.pose-preset small {
  font-size: 11px;
  color: var(--muted);
}
.pose-preset-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: transparent;
}
.pose-preset[aria-pressed='true'] .pose-preset-dot {
  background: var(--blue);
}
.pose-preview-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 11px;
}
.pose-preview-heading h2 {
  font-size: 14px;
}
.pose-preview-heading > span {
  font-size: 11px;
  color: var(--muted);
}
.pose-camera-tools {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  align-items: center;
  margin-top: 10px;
}
.pose-camera-tools > div {
  display: flex;
  gap: 3px;
  flex-wrap: wrap;
}
.pose-camera-tools button:not(.icon-button) {
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: white;
  color: var(--muted);
  font-size: 11px;
}
.pose-camera-tools .icon-button {
  width: 27px;
  min-height: 27px;
  height: 27px;
  flex-basis: 27px;
  border: 1px solid var(--line);
}
.pose-camera-tools svg {
  width: 13px;
  height: 13px;
}
.pose-interaction-hint {
  margin-top: 9px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--muted);
}
.pose-controls {
  display: flex;
  flex-direction: column;
  gap: 13px;
}
.pose-controls .pose-section-heading {
  margin: 0;
}
.pose-angle-controls {
  display: grid;
  gap: 15px;
  padding: 4px 0 7px;
}
.pose-slider {
  display: grid;
  gap: 7px;
  font-size: 12px;
  color: #58686c;
}
.pose-slider > span {
  display: flex;
  gap: 7px;
  align-items: center;
}
.pose-slider strong {
  margin-left: auto;
  font-weight: 450;
  color: var(--muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}
.pose-slider i {
  display: grid;
  place-items: center;
  font-style: normal;
  font-size: 10px;
  border-radius: 4px;
  width: 16px;
  height: 16px;
  background: #fbefef;
  color: #c4777a;
}
.pose-slider i[data-axis='y'] {
  background: #edf7f0;
  color: #6c9e80;
}
.pose-slider i[data-axis='z'] {
  background: #edf3fc;
  color: #728fba;
}
.pose-slider input {
  width: 100%;
  min-height: 22px;
  margin: 0;
  accent-color: var(--blue);
  cursor: pointer;
}
.pose-slider input:focus-visible {
  outline: 2px solid var(--focus-ring);
  outline-offset: 2px;
}
.pose-divider {
  border-top: 1px solid var(--line);
  padding-top: 16px;
}
.pose-display-options {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}
.pose-display-options :deep(.studio-check) {
  font-size: 12px;
}
.pose-control-note {
  font-size: 11px;
  line-height: 1.8;
  color: var(--muted);
}
@media (max-width: 1100px) {
  .pose-editor-layout {
    grid-template-columns: 138px minmax(0, 1fr);
    gap: 16px;
  }
  .pose-controls {
    grid-column: 1/-1;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    align-items: start;
  }
  .pose-controls .pose-section-heading,
  .pose-angle-controls,
  .pose-control-note {
    grid-column: 1/-1;
  }
  .pose-angle-controls {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .pose-preset-grid {
    max-height: 560px;
  }
}
@media (max-width: 650px) {
  .pose-editor-layout {
    grid-template-columns: minmax(0, 1fr);
  }
  .pose-presets {
    display: grid;
    gap: 7px;
  }
  .pose-presets > .pose-section-heading {
    margin-bottom: 0;
  }
  .pose-category-tabs {
    margin-bottom: 3px;
  }
  .pose-preset-grid {
    display: flex;
    max-height: none;
    overflow: auto;
    gap: 6px;
    padding-bottom: 7px;
  }
  .pose-preset {
    flex: 0 0 122px;
  }
  .pose-preview-heading > span {
    font-size: 10px;
  }
  .pose-controls {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .pose-angle-controls {
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
  }
  .pose-document-tools {
    width: 100%;
    margin-left: 0;
    justify-content: flex-end;
  }
  .pose-editor-toolbar {
    gap: 8px;
  }
  .pose-mode-switch button {
    padding: 6px 9px;
    font-size: 12px;
  }
  .pose-camera-tools {
    align-items: flex-start;
  }
  .pose-camera-tools button:not(.icon-button) {
    padding: 6px;
    font-size: 11px;
  }
}
/* 工作室模式使用真实可用高度：画布占剩余空间，长列表和设置独立滚动。 */
.pose-editor-studio {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}
.pose-editor-studio .pose-editor-toolbar {
  flex: none;
  gap: 10px;
  padding-bottom: 10px;
}
.pose-editor-studio .pose-editor-layout {
  flex: 1;
  min-height: 0;
  grid-template-columns: 170px minmax(0, 1fr) 240px;
  gap: 16px;
}
.pose-editor-studio .pose-presets {
  display: flex;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
}
.pose-editor-studio .pose-presets > .pose-section-heading,
.pose-editor-studio .pose-category-tabs {
  flex: none;
}
.pose-editor-studio .pose-preset-grid {
  display: grid;
  flex: 1;
  align-content: start;
  min-height: 0;
  max-height: none;
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
}
.pose-editor-studio .pose-preview-panel {
  display: flex;
  min-height: 0;
  flex-direction: column;
}
.pose-editor-studio .pose-preview-panel :deep(.pose-viewport-wrap) {
  flex: 1;
  height: auto;
  min-height: 0;
}
.pose-editor-studio .pose-preview-heading,
.pose-editor-studio .pose-camera-tools,
.pose-editor-studio .pose-interaction-hint {
  flex: none;
}
.pose-editor-studio .pose-controls {
  display: flex;
  align-items: stretch;
  grid-column: auto;
  min-height: 0;
  padding-left: 14px;
  padding-right: 4px;
  border-left: 1px solid var(--line);
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
}
.pose-editor-studio .pose-joint-settings,
.pose-editor-studio .pose-composition-settings {
  display: flex;
  flex: none;
  flex-direction: column;
  gap: 13px;
}
.pose-editor-studio .pose-joint-settings > .pose-section-heading {
  margin: 0;
}
.pose-editor-studio .pose-angle-controls {
  grid-template-columns: minmax(0, 1fr);
}
.pose-editor-studio .pose-display-options {
  grid-template-columns: 1fr;
}
.pose-editor-studio > .inline-message {
  flex: none;
  margin: 0;
}
.pose-workspace-tools button {
  flex: 1;
  min-height: 34px;
  padding: 6px 9px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: white;
  font-size: 13px;
  color: var(--muted);
}
.pose-workspace-tools button[aria-pressed='true'] {
  background: var(--blue-tint);
  border-color: #b8cdce;
  color: var(--blue);
}
.pose-workspace-tools button:focus-visible {
  outline: 2px solid var(--focus-ring);
  outline-offset: 2px;
}
/* 依据弹窗实际内容宽度切换，普通窗口与放大窗口可使用各自合适的面板布局。 */
@container pose-workspace (max-width: 1000px) {
  .pose-editor-studio .pose-workspace-tools {
    display: flex;
    flex: none;
    gap: 7px;
  }
  .pose-editor-studio .pose-editor-layout {
    grid-template-columns: minmax(0, 1fr) 240px;
  }
  .pose-editor-studio .pose-preview-panel {
    grid-column: 1;
    grid-row: 1;
  }
  .pose-editor-studio .pose-presets,
  .pose-editor-studio .pose-controls {
    grid-column: 2;
    grid-row: 1;
  }
  .pose-editor-studio:not([data-panel='presets']) .pose-presets,
  .pose-editor-studio[data-panel='presets'] .pose-controls,
  .pose-editor-studio:not([data-panel='joints']) .pose-joint-settings,
  .pose-editor-studio:not([data-panel='composition']) .pose-composition-settings {
    display: none;
  }
  .pose-editor-studio .pose-composition-settings .pose-divider {
    border: 0;
    padding: 0;
    margin: 0;
  }
  .pose-editor-studio .pose-angle-controls {
    gap: 20px;
  }
}
@container pose-workspace (max-width: 620px) {
  .pose-editor-studio {
    gap: 8px;
  }
  .pose-editor-studio .pose-editor-toolbar {
    gap: 5px;
    padding-bottom: 7px;
  }
  .pose-editor-studio .pose-mode-switch button {
    min-height: 32px;
    padding: 6px 8px;
    font-size: 12px;
  }
  .pose-editor-studio .pose-document-tools {
    gap: 12px;
  }
  .pose-editor-studio .pose-history-tools {
    margin-left: auto;
  }
  .pose-editor-studio .pose-history-tools .icon-button {
    width: 28px;
    height: 32px;
    min-height: 32px;
    flex-basis: 28px;
  }
  .pose-editor-studio .pose-editor-layout {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(130px, 1fr) minmax(125px, 0.85fr);
    gap: 10px;
  }
  .pose-editor-studio .pose-presets,
  .pose-editor-studio .pose-controls {
    grid-column: 1;
    grid-row: 2;
    border: 0;
    border-top: 1px solid var(--line);
    padding: 10px 3px 0;
  }
  .pose-editor-studio .pose-preview-heading {
    margin-bottom: 6px;
  }
  .pose-editor-studio .pose-camera-tools {
    margin-top: 6px;
    gap: 4px;
  }
  .pose-editor-studio .pose-camera-tools button:not(.icon-button) {
    min-height: 28px;
    padding-inline: 6px;
  }
  .pose-editor-studio .pose-interaction-hint {
    display: none;
  }
  .pose-editor-studio .pose-angle-controls {
    gap: 10px;
  }
  .pose-editor-studio .pose-slider input {
    min-height: 30px;
  }
  .pose-editor-studio .pose-preset-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .pose-editor-studio .pose-preset {
    min-height: 46px;
    padding: 7px;
  }
}
/* 仅在短屏手机放开编辑器高度；画布和完整关节滑杆随正文滚动，主操作留在固定页脚。 */
@media (max-width: 620px) and (max-height: 660px) {
  .pose-editor-studio {
    flex: none;
    width: 100%;
  }
  .pose-editor-studio .pose-editor-layout {
    flex: none;
    grid-template-rows: 280px auto;
  }
  .pose-editor-studio .pose-preview-panel :deep(.pose-viewport-wrap) {
    min-height: 180px;
  }
  .pose-editor-studio .pose-controls {
    overflow: visible;
    scrollbar-gutter: auto;
  }
  .pose-editor-studio .pose-preset-grid {
    flex: none;
    max-height: 260px;
  }
}
/* 独立编辑页不重复显示图库；保留画布和可切换的关节/构图检查器。 */
.pose-editor-compact .pose-presets {
  display: none;
}
.pose-editor-compact .pose-workspace-tools button:first-child {
  display: none;
}
.pose-editor-compact .pose-editor-layout {
  grid-template-columns: minmax(0, 1fr) 240px;
}
@container pose-workspace (max-width: 620px) {
  .pose-editor-compact .pose-editor-layout {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: minmax(150px, 1fr) minmax(125px, 0.7fr);
  }
  .pose-editor-compact .pose-name-field input {
    width: 125px;
  }
  .pose-editor-compact .pose-preview-heading > span {
    display: none;
  }
}
</style>
