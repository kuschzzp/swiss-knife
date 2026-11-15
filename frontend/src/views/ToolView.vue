<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import {
  IconArrowsDiagonal, IconDownload, IconLoader2, IconPhoto, IconRefresh, IconSparkles, IconUpload, IconUserSquareRounded,
} from '@tabler/icons-vue'
import { api } from '../api'
import { operations } from '../router'
import type { Operation } from '../router'
import { useStudio } from '../studio'
import JobStatus from '../components/JobStatus.vue'

const props = defineProps<{ operation: Operation }>()
const tool = operations[props.operation]
const toolIcons = { 'remove-background': IconUserSquareRounded, upscale: IconArrowsDiagonal, enhance: IconSparkles }
const { ready, requireAccount, handleUnauthorized } = useStudio()

const input = ref<HTMLInputElement | null>(null)
const original = ref<File | null>(null)
const originalUrl = ref('')
const resultUrl = ref('')
const scale = ref(2)
const busy = ref(false)
const error = ref('')
const drag = ref(false)
let disposed = false

function clearResult() {
  if (resultUrl.value) URL.revokeObjectURL(resultUrl.value)
  resultUrl.value = ''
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
  if (originalUrl.value) URL.revokeObjectURL(originalUrl.value)
  clearResult()
  original.value = file
  originalUrl.value = URL.createObjectURL(file)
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
      resultUrl.value = URL.createObjectURL(result)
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
  if (originalUrl.value) URL.revokeObjectURL(originalUrl.value)
})
</script>

<template>
  <section class="image-tool page-section" aria-labelledby="tool-title">
    <header class="page-heading">
      <div class="page-identity">
        <span class="page-icon"><component :is="toolIcons[operation]" aria-hidden="true" /></span>
        <h1 id="tool-title">{{ tool.title }}</h1>
      </div>
      <RouterLink class="button secondary" :to="{ name: 'workspace' }"><IconPhoto /> 前往创作</RouterLink>
    </header>
    <div class="editor-panels">
      <section class="editor-panel work-panel" aria-labelledby="original-title">
        <div class="panel-heading editor-panel-header">
          <h2 id="original-title"><span class="panel-step">01</span> 原图</h2>
          <button class="button secondary small" type="button" :disabled="busy" @click="input?.click()"><IconUpload /> {{ original ? '替换图片' : '上传图片' }}</button>
          <input ref="input" class="file-input" type="file" accept="image/png,image/jpeg,image/webp" aria-label="上传原图" @change="change">
        </div>
        <div class="editor-preview" :class="{ 'drag-active': drag }" @dragover.prevent="drag = true" @dragleave.self="drag = false" @drop.prevent="drop">
          <img v-if="originalUrl" :src="originalUrl" alt="已上传的原图">
          <button v-else class="upload-target" type="button" @click="input?.click()"><IconUpload aria-hidden="true" /><strong>选择或拖入原图</strong></button>
        </div>
        <p class="editor-note">{{ original?.name || 'PNG、JPEG、WebP · 最大 12 MB' }}</p>
      </section>

      <section class="editor-panel work-panel" aria-labelledby="processed-title" :aria-busy="busy">
        <div class="panel-heading editor-panel-header">
          <h2 id="processed-title"><span class="panel-step">02</span> 处理结果</h2>
          <JobStatus v-if="resultUrl && !busy" status="succeeded" aria-live="polite" />
        </div>
        <div class="editor-preview" :class="{ checkerboard: operation === 'remove-background' && resultUrl }" aria-live="polite">
          <div v-if="busy" class="editor-state"><IconLoader2 class="spinner" aria-hidden="true" /><strong>正在处理图片</strong></div>
          <img v-else-if="resultUrl" :key="resultUrl" class="reveal-result" :src="resultUrl" alt="已处理的图片">
          <div v-else class="editor-state"><IconPhoto aria-hidden="true" /><strong>处理结果会显示在这里</strong></div>
        </div>
        <p class="editor-note">{{ resultUrl ? 'PNG 图片' : '处理后的图片可下载为 PNG' }}</p>
      </section>
    </div>

    <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>

    <div class="editor-controls work-panel">
      <div class="button-row">
        <span v-if="operation === 'remove-background'" class="option-chip">透明背景</span>
        <div v-if="operation === 'upscale'" class="segmented-control" role="group" aria-label="放大倍数">
          <button v-for="factor in [2, 4]" :key="factor" type="button" :aria-pressed="scale === factor" :disabled="busy"
            @click="selectScale(factor)">{{ factor }} 倍</button>
        </div>
        <span class="option-chip">PNG</span>
      </div>
      <div class="button-row">
        <button class="button" :class="resultUrl ? 'secondary' : 'primary'" type="button" :disabled="busy || !ready" @click="original ? processImage() : input?.click()">
          <IconLoader2 v-if="busy" class="spinner" aria-hidden="true" />
          <IconRefresh v-else-if="resultUrl" aria-hidden="true" />
          <IconUpload v-else-if="!original" aria-hidden="true" />
          {{ busy ? '正在处理…' : resultUrl ? '重新处理' : original ? tool.action : '选择图片' }}
        </button>
        <a v-if="resultUrl" class="button primary" :href="resultUrl" :download="tool.filename"><IconDownload /> 下载 PNG</a>
      </div>
    </div>
  </section>
</template>
