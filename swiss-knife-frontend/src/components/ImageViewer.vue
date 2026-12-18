<script setup lang="ts">
/** 全站沉浸式看图；复用业务弹窗的焦点、层级和滚动锁定，提示词由详情承载。 */
import { computed, nextTick, ref, watch } from 'vue'
import {
  IconChevronLeft,
  IconChevronRight,
  IconDownload,
  IconEdit,
  IconExternalLink,
  IconLoader2,
  IconPhotoOff,
  IconZoomIn,
  IconZoomOut,
} from '@tabler/icons-vue'
import StudioDialog from './StudioDialog.vue'

const props = defineProps<{
  url: string | null
  urls?: string[]
  download?: string
  filename?: string
  label?: string
  openInNewTab?: boolean
  editable?: boolean
  editBusy?: boolean
}>()
const emit = defineEmits<{ close: []; edit: []; switch: [url: string] }>()
const visible = ref(false)
const loading = ref(true)
const failed = ref(false)
const image = ref<HTMLImageElement>()
const stage = ref<HTMLElement>()
const naturalSize = ref({ width: 0, height: 0 })
const zoom = ref<number | null>(null)
const urls = computed(() =>
  props.url && props.urls?.includes(props.url) ? props.urls : props.url ? [props.url] : [],
)
const index = computed(() => urls.value.indexOf(props.url || ''))
const imageStyle = computed(() =>
  zoom.value === null
    ? undefined
    : {
        width: `${naturalSize.value.width * zoom.value}px`,
        height: `${naturalSize.value.height * zoom.value}px`,
        maxWidth: 'none',
        maxHeight: 'none',
      },
)
watch(
  () => props.url,
  async (url) => {
    loading.value = true
    failed.value = false
    zoom.value = null
    naturalSize.value = { width: 0, height: 0 }
    visible.value = !!url
    await nextTick()
    stage.value?.scrollTo(0, 0)
  },
  { immediate: true },
)
function handleClose() {
  visible.value = false
  emit('close')
}
function loaded(event: Event) {
  const img = event.currentTarget as HTMLImageElement
  naturalSize.value = { width: img.naturalWidth, height: img.naturalHeight }
  loading.value = false
}
function loadFailed() {
  failed.value = true
  loading.value = false
}
function select(delta: number) {
  if (urls.value.length < 2) return
  emit('switch', urls.value[(index.value + delta + urls.value.length) % urls.value.length]!)
}
async function setZoom(value: number | null) {
  zoom.value = value
  await nextTick()
  const viewport = stage.value
  if (viewport) {
    viewport.scrollLeft = (viewport.scrollWidth - viewport.clientWidth) / 2
    viewport.scrollTop = (viewport.scrollHeight - viewport.clientHeight) / 2
  }
}
function scale(factor: number) {
  if (!image.value || !naturalSize.value.width) return
  const current = zoom.value ?? image.value.clientWidth / naturalSize.value.width
  void setZoom(Math.min(8, Math.max(0.05, current * factor)))
}
</script>

<template>
  <StudioDialog
    v-model="visible"
    fullscreen
    append-to-body
    class="image-viewer-dialog"
    modal-class="image-viewer-overlay"
    title="图片预览"
    aria-label="图片预览"
    :close-on-click-modal="true"
    :close-on-press-escape="true"
    @keydown.left.stop.prevent="select(-1)"
    @keydown.right.stop.prevent="select(1)"
    @close="handleClose"
  >
    <template #header><span class="viewer-sr-only">图片预览</span></template>
    <div class="viewer-layout">
      <div
        ref="stage"
        class="viewer-stage"
        tabindex="0"
        aria-label="图片，可滚动查看放大后的细节"
        @click.self="handleClose"
      >
        <div class="viewer-canvas" @click.self="handleClose">
          <img
            v-if="url && !failed"
            ref="image"
            :key="url"
            :src="url"
            :alt="label || '预览图片'"
            :style="imageStyle"
            :class="{ 'is-loading': loading }"
            referrerpolicy="no-referrer"
            @load="loaded"
            @error="loadFailed"
          />
        </div>
      </div>
      <div v-if="loading || failed" class="viewer-state" role="status">
        <IconPhotoOff v-if="failed" aria-hidden="true" />
        <IconLoader2 v-else class="spinner" aria-hidden="true" />
        <span>{{ failed ? '图片暂时无法加载，可尝试在新标签页打开' : '正在加载原图…' }}</span>
      </div>
      <button
        v-if="urls.length > 1"
        type="button"
        class="viewer-control viewer-previous"
        aria-label="上一张图片"
        @click="select(-1)"
      >
        <IconChevronLeft aria-hidden="true" />
      </button>
      <button
        v-if="urls.length > 1"
        type="button"
        class="viewer-control viewer-next"
        aria-label="下一张图片"
        @click="select(1)"
      >
        <IconChevronRight aria-hidden="true" />
      </button>
    </div>
    <template #footer>
      <div class="viewer-toolbar" role="group" aria-label="图片操作">
        <span v-if="urls.length > 1" class="viewer-position" aria-live="polite"
          >{{ index + 1 }} / {{ urls.length }}</span
        >
        <button
          type="button"
          class="viewer-control"
          aria-label="缩小图片"
          title="缩小"
          :disabled="loading || failed || (zoom !== null && zoom <= 0.05)"
          @click="scale(0.8)"
        >
          <IconZoomOut aria-hidden="true" />
        </button>
        <button
          type="button"
          class="viewer-control viewer-zoom"
          :disabled="loading || failed"
          :aria-label="zoom === null ? '查看原始尺寸' : '适应屏幕'"
          @click="setZoom(zoom === null ? 1 : null)"
        >
          {{ zoom === null ? '适应' : `${Math.round(zoom * 100)}%` }}
        </button>
        <button
          type="button"
          class="viewer-control"
          aria-label="放大图片"
          title="放大"
          :disabled="loading || failed || (zoom !== null && zoom >= 8)"
          @click="scale(1.25)"
        >
          <IconZoomIn aria-hidden="true" />
        </button>
        <a
          v-if="url && (openInNewTab || failed)"
          class="viewer-control"
          :href="url"
          target="_blank"
          rel="noopener noreferrer"
          aria-label="新标签页打开原图"
          title="新标签页打开"
          ><IconExternalLink aria-hidden="true"
        /></a>
        <button
          v-if="editable"
          type="button"
          class="viewer-control"
          :disabled="editBusy || loading || failed"
          :aria-label="editBusy ? '正在读取原图' : '编辑图片'"
          title="编辑图片"
          @click="emit('edit')"
        >
          <IconLoader2 v-if="editBusy" class="spinner" aria-hidden="true" /><IconEdit
            v-else
            aria-hidden="true"
          />
        </button>
        <a
          v-if="download"
          class="viewer-control"
          :href="download"
          :download="filename || ''"
          aria-label="下载原图"
          title="下载原图"
          ><IconDownload aria-hidden="true"
        /></a>
      </div>
    </template>
  </StudioDialog>
</template>

<style>
.image-viewer-overlay.el-overlay {
  background: rgb(13 20 22 / 64%);
  -webkit-backdrop-filter: blur(18px);
  backdrop-filter: blur(18px);
}
.studio-dialog.image-viewer-dialog.el-dialog.is-fullscreen {
  --el-dialog-bg-color: transparent;
  --el-dialog-box-shadow: none;
  background: transparent;
  box-shadow: none;
  color: #fff;
}
.image-viewer-dialog > .el-dialog__header {
  height: calc(60px + env(safe-area-inset-top));
  padding: 0;
  border: 0;
}
.image-viewer-dialog .el-dialog__headerbtn {
  display: grid;
  place-items: center;
  padding: 0;
  line-height: 1;
  top: max(12px, env(safe-area-inset-top));
  right: max(16px, env(safe-area-inset-right));
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: rgb(15 22 25 / 65%);
}
.image-viewer-dialog .el-dialog__headerbtn .el-dialog__close {
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
  color: #fff;
  font-size: 24px;
}
.image-viewer-dialog > .el-dialog__body {
  display: flex;
  padding: 0;
  overflow: hidden;
  scrollbar-gutter: auto;
}
.image-viewer-dialog > .el-dialog__footer {
  display: flex;
  justify-content: center;
  padding: 12px 12px calc(16px + env(safe-area-inset-bottom));
  border: 0;
  background: transparent;
}
.viewer-layout {
  position: relative;
  display: flex;
  flex: 1;
  min-width: 0;
  min-height: 0;
}
.viewer-stage {
  flex: 1;
  min-width: 0;
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: rgb(255 255 255 / 45%) transparent;
}
.viewer-canvas {
  display: flex;
  width: max-content;
  min-width: 100%;
  height: 100%;
  min-height: 100%;
}
.viewer-canvas img {
  display: block;
  flex: 0 0 auto;
  width: auto;
  height: auto;
  max-width: calc(100vw - 32px);
  max-height: 100%;
  object-fit: contain;
  margin: auto;
}
.viewer-canvas img.is-loading {
  opacity: 0;
}
.viewer-state {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 24px;
  text-align: center;
  pointer-events: none;
}
.viewer-toolbar {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 4px;
  max-width: 100%;
  padding: 4px;
  border: 1px solid rgb(255 255 255 / 16%);
  border-radius: 28px;
  background: rgb(15 22 25 / 78%);
  color: #fff;
}
.viewer-control {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  min-width: 44px;
  height: 44px;
  padding: 8px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: #fff;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.viewer-control svg {
  width: 20px;
  height: 20px;
}
.viewer-control:hover:not(:disabled),
.image-viewer-dialog .el-dialog__headerbtn:hover {
  background: rgb(255 255 255 / 18%);
}
.viewer-control:disabled {
  opacity: 0.4;
  cursor: default;
}
.viewer-control:focus-visible,
.viewer-stage:focus-visible,
.image-viewer-dialog .el-dialog__headerbtn:focus-visible {
  outline: 2px solid #fff;
  outline-offset: -3px;
}
.viewer-zoom {
  min-width: 56px;
  border-radius: 22px;
}
.viewer-position {
  padding: 0 8px;
  font-size: 12px;
  white-space: nowrap;
}
.viewer-previous,
.viewer-next {
  position: absolute;
  top: calc(50% - 22px);
  background: rgb(15 22 25 / 65%);
}
.viewer-previous {
  left: max(12px, env(safe-area-inset-left));
}
.viewer-next {
  right: max(12px, env(safe-area-inset-right));
}
.viewer-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
@media (prefers-reduced-motion: reduce) {
  .image-viewer-overlay .dialog-fade-enter-active,
  .image-viewer-overlay .dialog-fade-leave-active {
    animation: none;
    transition: none;
  }
}
</style>
