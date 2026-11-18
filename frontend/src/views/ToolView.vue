<script setup lang="ts">
/**
 * 本地图片工具页面：共用抠图、放大与增强的上传/处理/下载界面。
 * operation 只决定接口与展示配置；处理结果属于当前页面，不写入生图任务队列。
 */
import { onUnmounted, ref } from 'vue'
import { IconDownload, IconLoader2, IconPhoto, IconRefresh, IconUpload } from '@tabler/icons-vue'
import { api } from '../api'
import { useObjectUrl } from '../shared/useObjectUrl'
import { operations } from '../features/tools/operations'
import type { Operation } from '../features/tools/operations'
import { useStudio } from '../studio'
import JobStatus from '../components/JobStatus.vue'

const props = defineProps<{ operation: Operation }>()
const tool = operations[props.operation]
const { ready, requireAccount, handleUnauthorized } = useStudio()

const input = ref<HTMLInputElement | null>(null)
const original = ref<File | null>(null)
const processed = ref<Blob | null>(null)
const originalUrl = useObjectUrl(original)
const resultUrl = useObjectUrl(processed)
const scale = ref(2)
const busy = ref(false)
const error = ref('')
const drag = ref(false)
let disposed = false

function clearResult() {
  processed.value = null
}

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
  busy.value = true
  error.value = ''
  const form = new FormData()
  form.append('image', original.value)
  if (props.operation === 'upscale') form.append('scale', String(scale.value))
  try {
    const result = await api<Blob>(`tools/${props.operation}/`, form, 'blob')
    if (!disposed) {
      clearResult()
      processed.value = result
    }
  } catch (cause) {
    if (!disposed) {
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
</script>

<template>
  <section class="image-tool page-section" aria-labelledby="tool-title">
    <h1 id="tool-title" class="sr-only">{{ tool.title }}</h1>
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
            <IconUpload aria-hidden="true" /><strong>选择或拖入原图</strong>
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
        <p class="editor-note">{{ resultUrl ? 'PNG 图片' : '处理后的图片可下载为 PNG' }}</p>
      </section>
    </div>

    <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>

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
