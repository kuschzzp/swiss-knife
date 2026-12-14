<script setup lang="ts">
/** 三个本地图片工具共用的紧凑单画布工作区。 */
import { ref } from 'vue'
import { IconDownload, IconLoader2, IconPhoto, IconRefresh, IconUpload } from '@tabler/icons-vue'
import { operations } from './operations'
import type { Operation } from './operations'
import type { ImageToolSource, ImageToolZoom } from './useImageToolPreview'

const props = defineProps<{
  operation: Operation
  original: File | null
  originalUrl: string
  resultUrl: string
  activeUrl: string
  source: ImageToolSource
  zoom: ImageToolZoom
  hasResult: boolean
  scale: number
  busy: boolean
  ready: boolean
  sizeLabel: string
}>()
const emit = defineEmits<{
  selectFile: [file?: File]
  process: []
  scaleChange: [scale: number]
  sourceChange: [source: ImageToolSource]
  zoomChange: [zoom: ImageToolZoom]
  imageLoad: [image: HTMLImageElement]
}>()

const tool = operations[props.operation]
const input = ref<HTMLInputElement | null>(null)
const drag = ref(false)
const scaleOptions = [
  { label: '2 倍', value: 2 },
  { label: '4 倍', value: 4 },
]
const sourceOptions = [
  { label: '原图', value: 'original' },
  { label: '处理结果', value: 'result' },
]
const zoomOptions = [
  { label: '适应画布', value: 'fit' },
  { label: '100%', value: 'actual' },
]

function change(event: Event) {
  const target = event.target as HTMLInputElement
  emit('selectFile', target.files?.[0])
  target.value = ''
}

function drop(event: DragEvent) {
  drag.value = false
  emit('selectFile', event.dataTransfer?.files[0])
}

function selectSource(value: string | number | boolean) {
  emit('sourceChange', value === 'result' ? 'result' : 'original')
}

function selectZoom(value: string | number | boolean) {
  emit('zoomChange', value === 'actual' ? 'actual' : 'fit')
}
</script>

<template>
  <section class="image-tool page-section" :aria-labelledby="`tool-${operation}-title`">
    <header class="tool-toolbar">
      <h1 :id="`tool-${operation}-title`">{{ tool.title }}</h1>
      <div class="tool-actions">
        <input
          ref="input"
          class="file-input"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          aria-label="上传原图"
          @change="change"
        />
        <ElButton class="replace-button" size="small" :disabled="busy" @click="input?.click()">
          <IconUpload aria-hidden="true" />{{ original ? '替换图片' : '选择图片' }}
        </ElButton>
        <ElSegmented
          v-if="operation === 'upscale'"
          :model-value="scale"
          :options="scaleOptions"
          :disabled="busy"
          aria-label="放大倍数"
          @change="emit('scaleChange', Number($event))"
        />
        <ElButton
          v-if="original"
          type="primary"
          :loading="busy"
          :disabled="!ready"
          @click="emit('process')"
        >
          <IconRefresh v-if="hasResult" aria-hidden="true" />
          {{ busy ? '正在处理…' : hasResult ? '重新处理' : tool.action }}
        </ElButton>
        <a
          v-if="resultUrl"
          class="button primary download-button"
          :href="resultUrl"
          :download="tool.filename"
        >
          <IconDownload aria-hidden="true" />下载 PNG
        </a>
      </div>
    </header>

    <section
      class="tool-canvas"
      :class="{ 'has-image': originalUrl }"
      :aria-label="`${tool.title}画布`"
      :aria-busy="busy"
    >
      <div v-if="originalUrl" class="canvas-toolbar">
        <ElSegmented
          v-if="hasResult"
          :model-value="source"
          :options="sourceOptions"
          :disabled="busy"
          aria-label="选择预览图片"
          @change="selectSource"
        />
        <ElSegmented
          :model-value="zoom"
          :options="zoomOptions"
          aria-label="预览缩放"
          @change="selectZoom"
        />
      </div>

      <div
        class="canvas-stage"
        :class="{
          'drag-active': drag,
          'zoom-actual': zoom === 'actual',
          checkerboard: operation === 'remove-background' && source === 'result',
        }"
        @dragover.prevent="drag = true"
        @dragleave.self="drag = false"
        @drop.prevent="drop"
      >
        <img
          v-if="activeUrl"
          :key="activeUrl"
          :src="activeUrl"
          :alt="source === 'result' ? '处理后的图片' : '已上传的原图'"
          @load="emit('imageLoad', $event.currentTarget as HTMLImageElement)"
        />
        <button v-else class="canvas-empty" type="button" @click="input?.click()">
          <IconPhoto aria-hidden="true" />
          <strong>选择图片或拖入画布</strong>
          <span>PNG、JPEG、WebP · 最大 12 MB</span>
        </button>
        <div v-if="busy" class="processing-overlay" role="status" aria-live="polite">
          <IconLoader2 class="spinner" aria-hidden="true" />正在处理图片…
        </div>
      </div>

      <footer class="canvas-footer">
        <span class="canvas-filename" :title="original?.name || ''">{{
          original?.name || '尚未选择图片'
        }}</span>
        <span v-if="sizeLabel" class="canvas-size">{{ sizeLabel }}</span>
        <span v-if="hasResult" class="canvas-status">处理完成</span>
      </footer>
    </section>
  </section>
</template>

<style scoped>
.image-tool {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
  height: calc(100dvh - var(--header-height) - 42px);
  min-height: 360px;
  padding-top: 0;
}
.tool-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 48px;
  flex: none;
}
.tool-toolbar h1 {
  flex: none;
  font-size: 20px;
  font-weight: 600;
  letter-spacing: -0.035em;
}
.tool-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}
.tool-actions :deep(.el-segmented) {
  min-height: 36px;
}
.replace-button :deep(svg),
.download-button svg {
  width: 16px;
  height: 16px;
}
.download-button {
  min-height: 32px;
  padding: 7px 12px;
  border-radius: var(--button-small-radius);
  font-size: 13px;
}
.tool-canvas {
  display: grid;
  grid-template-rows: minmax(0, 1fr) 38px;
  flex: 1 1 auto;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--control-radius);
  background: var(--white);
}
.tool-canvas.has-image {
  grid-template-rows: 42px minmax(0, 1fr) 38px;
}
.canvas-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-width: 0;
  padding: 5px 12px;
  border-bottom: 1px solid var(--line);
  background: #fff;
}
.canvas-toolbar :deep(.el-segmented) {
  min-height: 30px;
  --el-segmented-padding: 2px;
}
.canvas-stage {
  position: relative;
  display: flex;
  align-items: safe center;
  justify-content: safe center;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  background: #f1f3f3;
  overscroll-behavior: contain;
}
.canvas-stage.drag-active {
  background-color: #eaf0f0;
  box-shadow: inset 0 0 0 2px var(--accent);
}
.canvas-stage > img {
  display: block;
  width: auto;
  height: auto;
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}
.canvas-stage.zoom-actual {
  overflow: auto;
}
.canvas-stage.zoom-actual > img {
  flex: none;
  max-width: none;
  max-height: none;
}
.canvas-stage.checkerboard {
  background: repeating-conic-gradient(#e5e8e8 0 25%, #fff 0 50%) 0 / 20px 20px;
}
.canvas-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  width: min(100%, 420px);
  min-height: 180px;
  margin: 24px;
  padding: 24px;
  border: 1px dashed #cbd3d5;
  border-radius: var(--control-radius);
  background: #ffffffb8;
  color: var(--ink);
  transition:
    border-color var(--motion-fast),
    background-color var(--motion-fast);
}
.canvas-empty:hover {
  border-color: #9eafb4;
  background: #fff;
}
.canvas-empty svg {
  width: 28px;
  height: 28px;
  color: var(--muted);
}
.canvas-empty strong {
  font-size: 14px;
  font-weight: 550;
}
.canvas-empty span {
  color: var(--muted);
  font-size: 12px;
}
.processing-overlay {
  position: absolute;
  inset: auto 14px 14px auto;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border: 1px solid #ffffffa8;
  border-radius: var(--button-small-radius);
  background: #fffe;
  box-shadow: var(--surface-shadow);
  color: var(--ink);
  font-size: 13px;
  pointer-events: none;
}
.processing-overlay > svg {
  width: 16px;
  height: 16px;
}
.canvas-footer {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
  padding: 0 12px;
  border-top: 1px solid var(--line);
  background: #fff;
  color: var(--muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.canvas-filename {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.canvas-size {
  flex: none;
  white-space: nowrap;
}
.canvas-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
  color: var(--success);
  white-space: nowrap;
}
.canvas-status::before {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  content: '';
}
@media (max-width: 860px) {
  .image-tool {
    height: calc(100dvh - 62px - 26px);
    min-height: 340px;
  }
}
@media (max-width: 600px) {
  .image-tool {
    gap: 8px;
    height: auto;
    min-height: calc(100dvh - 62px - 26px);
  }
  .tool-toolbar {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
  }
  .tool-toolbar h1 {
    font-size: 18px;
  }
  .tool-actions {
    justify-content: flex-start;
    width: 100%;
  }
  .tool-actions :deep(.el-button) {
    min-height: 36px;
    padding-inline: 10px;
  }
  .tool-canvas {
    grid-template-rows: minmax(240px, 1fr) 36px;
    min-height: 340px;
  }
  .tool-canvas.has-image {
    grid-template-rows: 42px minmax(240px, 1fr) 36px;
  }
  .canvas-toolbar {
    gap: 6px;
    padding-inline: 7px;
  }
  .canvas-toolbar :deep(.el-segmented__item-label) {
    padding-inline: 7px;
    font-size: 12px;
  }
  .canvas-footer {
    gap: 8px;
    padding-inline: 8px;
    font-size: 11px;
  }
  .canvas-size {
    font-size: 10px;
  }
}
</style>
