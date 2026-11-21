<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/**
 * 本地图片工具页面：共用抠图、放大与增强的上传/处理/下载界面。
 * operation 只决定接口与展示配置；处理结果属于当前页面，不写入生图任务队列。
 */
import { onUnmounted, ref, toRef, watch } from 'vue'
import { IconDownload, IconLoader2, IconPhoto, IconRefresh, IconUpload } from '@tabler/icons-vue'
import { api } from '../api'
import { useObjectUrl } from '../shared/useObjectUrl'
import { operations } from '../features/tools/operations'
import type { Operation } from '../features/tools/operations'
import { useStudio } from '../studio'
import JobStatus from '../components/JobStatus.vue'

const props = defineProps<{ operation: Operation }>()
const tool = operations[props.operation]
const studio = useStudio()
const { ready, requireAccount, handleUnauthorized } = studio
// 文件和倍率跨认证页保留，预览地址和处理结果仍由当前工具页自行创建与释放。
const toolDraft = studio.toolDrafts.forOperation(props.operation)
const input = ref<HTMLInputElement | null>(null)
const original = toRef(toolDraft, 'original')
const processed = ref<Blob | null>(null)
const originalUrl = useObjectUrl(original)
const resultUrl = useObjectUrl(processed)
const scale = toRef(toolDraft, 'scale')
const busy = ref(false)
const error = ref('')
const drag = ref(false)
let disposed = false

function clearResult() {
  processed.value = null
}

// 即使工具页没有卸载，退出或真实换号也必须立即移除旧账号的处理结果。
watch(() => studio.session.value.user?.username, clearResult, { flush: 'sync' })

function selectScale(factor: number) {
  if (factor === scale.value) return
  scale.value = factor
  clearResult()
}

function choose(file?: File) {
  if (busy.value || !file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    error.value = '请选择 PNG、JPEG 或 WebP 图片。'
    return
  }
  if (file.size > 12 * 1024 * 1024) {
    error.value = '请选择不超过 12 MB 的图片。'
    return
  }
  clearResult()
  original.value = file
  error.value = ''
}

function change(event: Event) {
  const target = event.target as HTMLInputElement
  choose(target.files?.[0])
  target.value = ''
}

function drop(event: DragEvent) {
  drag.value = false
  choose(event.dataTransfer?.files[0])
}

async function processImage() {
  if (busy.value || !ready.value || !original.value || !requireAccount()) return
  const version = studio.identityVersion()
  busy.value = true
  error.value = ''
  const form = new FormData()
  form.append('image', original.value)
  if (props.operation === 'upscale') form.append('scale', String(scale.value))
  try {
    const result = await api<Blob>(`tools/${props.operation}/`, form, 'blob')
    if (!disposed && version === studio.identityVersion()) {
      clearResult()
      processed.value = result
    }
  } catch (cause) {
    if (!disposed && version === studio.identityVersion()) {
      handleUnauthorized(cause)
      error.value = (cause as Error).message
    }
  } finally {
    busy.value = false
  }
}

onUnmounted(() => {
  disposed = true
  clearResult()
})

useErrorToast(error)
</script>

<template>
  <section class="image-tool page-section" aria-labelledby="tool-title">
    <header class="tool-page-heading">
      <h1 class="sr-only" id="tool-title">{{ tool.title }}</h1>
      <span class="tool-format-note">PNG / JPEG / WebP · 最大 12 MB</span>
    </header>
    <div class="editor-panels">
      <section class="editor-panel work-panel" aria-labelledby="original-title">
        <div class="panel-heading editor-panel-header">
          <h2 id="original-title"><span class="panel-step">01</span> 原图</h2>
          <button
            class="button secondary small"
            type="button"
            :disabled="busy"
            @click="input?.click()"
          >
            <IconUpload /> {{ original ? '替换图片' : '上传图片' }}
          </button>
          <input
            ref="input"
            class="file-input"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            aria-label="上传原图"
            @change="change"
          />
        </div>
        <div
          class="editor-preview"
          :class="{ 'drag-active': drag }"
          @dragover.prevent="drag = true"
          @dragleave.self="drag = false"
          @drop.prevent="drop"
        >
          <img v-if="originalUrl" :src="originalUrl" alt="已上传的原图" />
          <button v-else class="upload-target" type="button" @click="input?.click()">
            <IconUpload aria-hidden="true" /><strong>选择或拖入原图</strong
            ><span>上传一张图片，开始处理</span>
          </button>
        </div>
        <p class="editor-note">{{ original?.name || 'PNG、JPEG、WebP · 最大 12 MB' }}</p>
      </section>

      <section class="editor-panel work-panel" aria-labelledby="processed-title" :aria-busy="busy">
        <div class="panel-heading editor-panel-header">
          <h2 id="processed-title"><span class="panel-step">02</span> 处理结果</h2>
          <JobStatus v-if="resultUrl && !busy" status="succeeded" aria-live="polite" />
        </div>
        <div
          class="editor-preview"
          :class="{ checkerboard: operation === 'remove-background' && resultUrl }"
          aria-live="polite"
        >
          <div v-if="busy" class="editor-state">
            <IconLoader2 class="spinner" aria-hidden="true" /><strong>正在处理图片</strong>
          </div>
          <img
            v-else-if="resultUrl"
            :key="resultUrl"
            class="reveal-result"
            :src="resultUrl"
            alt="已处理的图片"
          />
          <div v-else class="editor-state">
            <IconPhoto aria-hidden="true" /><strong>处理结果会显示在这里</strong>
          </div>
        </div>
      </section>
    </div>

    <div class="editor-controls work-panel">
      <div class="button-row">
        <span v-if="operation === 'remove-background'" class="option-chip">透明背景</span>
        <div
          v-if="operation === 'upscale'"
          class="segmented-control"
          role="group"
          aria-label="放大倍数"
        >
          <button
            v-for="factor in [2, 4]"
            :key="factor"
            type="button"
            :aria-pressed="scale === factor"
            :disabled="busy"
            @click="selectScale(factor)"
          >
            {{ factor }} 倍
          </button>
        </div>
        <span class="option-chip">PNG</span>
      </div>
      <div class="button-row">
        <button
          class="button"
          :class="resultUrl ? 'secondary' : 'primary'"
          type="button"
          :disabled="busy || !ready"
          @click="original ? processImage() : input?.click()"
        >
          <IconLoader2 v-if="busy" class="spinner" aria-hidden="true" />
          <IconRefresh v-else-if="resultUrl" aria-hidden="true" />
          <IconUpload v-else-if="!original" aria-hidden="true" />
          {{ busy ? '正在处理…' : resultUrl ? '重新处理' : original ? tool.action : '选择图片' }}
        </button>
        <a v-if="resultUrl" class="button primary" :href="resultUrl" :download="tool.filename"
          ><IconDownload /> 下载 PNG</a
        >
      </div>
    </div>
  </section>
</template>

<style scoped>
.image-tool {
  display: grid;
  gap: 24px;
  min-width: 0;
  padding-top: 32px;
}
.tool-page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 6px;
}
.tool-page-heading h1 {
  font-size: clamp(26px, 2.5vw, 30px);
  font-weight: 650;
  letter-spacing: -0.045em;
  line-height: 1.3;
}
.tool-page-heading p {
  margin-top: 10px;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.7;
}
.tool-format-note {
  color: var(--muted);
  font-size: 12px;
  white-space: nowrap;
}
.editor-panels {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 24px;
}
.editor-panel {
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 4px 18px #11171903;
  background: #fff;
}
.editor-panel-header {
  min-height: 74px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 22px;
  border-bottom: 1px solid var(--line);
}
.editor-panel-header h2 {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 15px;
  font-weight: 600;
}
.panel-step {
  display: inline;
  width: auto;
  height: auto;
  border-radius: 0;
  background: transparent;
  font-weight: 450;
  color: var(--muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.editor-preview {
  display: grid;
  margin: 0;
  overflow: hidden;
  place-items: center;
  height: clamp(280px, 44vh, 500px);
  padding: 24px;
  background: #f7f8f8;
  border: 0;
  border-radius: 0;
}
.editor-preview.drag-active {
  background: #eaf0f0;
  outline: 2px dashed #275565;
  outline-offset: -12px;
}
.editor-preview > img {
  position: static;
  display: block;
  width: 100%;
  height: 100%;
  max-height: 100%;
  object-fit: contain;
}
.editor-preview.checkerboard {
  background: repeating-conic-gradient(#eef0f0 0 25%, #fff 0 50%) 0 / 20px 20px;
}
.upload-target {
  display: flex;
  width: 100%;
  height: 100%;
  min-height: 200px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  padding: 24px;
  border: 1px dashed #cbd3d5;
  border-radius: 10px;
  background: #ffffff90;
  color: var(--ink);
}
.upload-target > svg {
  width: 30px;
  height: 30px;
  padding: 12px;
  box-sizing: content-box;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: white;
}
.upload-target strong,
.editor-state strong {
  font-size: 15px;
  font-weight: 550;
}
.upload-target span {
  font-size: 13px;
  color: var(--muted);
}
.editor-state {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 18px;
  color: var(--muted);
  text-align: center;
}
.editor-state > svg {
  width: 32px;
  height: 32px;
  stroke-width: 1.4;
}
.editor-note {
  min-height: 42px;
  padding: 12px 22px;
  color: var(--muted);
  font-size: 12px;
  overflow-wrap: anywhere;
  white-space: normal;
  background: white;
}
.editor-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 20px 0;
  border: 0;
  border-top: 1px solid var(--line);
  border-radius: 0;
  box-shadow: none;
  background: transparent;
}
.editor-controls .button-row {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.editor-controls .option-chip {
  background: transparent;
  padding: 0 8px 0 0;
  border: 0;
  color: var(--muted);
  font-size: 13px;
}
@media (max-width: 800px) {
  .editor-panels {
    gap: 16px;
  }
  .tool-format-note {
    display: none;
  }
  .editor-panel-header {
    padding: 16px;
  }
  .editor-preview {
    padding: 16px;
  }
}
@media (max-width: 600px) {
  .image-tool {
    padding-top: 22px;
    gap: 20px;
  }
  .editor-panels {
    grid-template-columns: minmax(0, 1fr);
  }
  .editor-preview {
    height: 300px;
  }
  .editor-controls > .button-row:last-child {
    width: 100%;
  }
  .editor-controls > .button-row:last-child > * {
    flex: 1;
  }
}
</style>
