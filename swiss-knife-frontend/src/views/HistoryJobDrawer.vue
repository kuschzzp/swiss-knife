<script setup lang="ts">
/**
 * 生成记录的右侧详情抽屉：集中展示单任务的图片、完整提示词、参数事实与时间线。
 * 组件不直接执行网络请求；预览、编辑、复用与删除全部交回父级处理。
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { IconCopy, IconDownload, IconEdit, IconLoader2, IconTrash, IconX } from '@tabler/icons-vue'
import { formatDate, formatSize } from '../api'
import type { Job, JobImage } from '../api'
import JobStatus from '../components/JobStatus.vue'
import JobFailureReason from '../components/JobFailureReason.vue'
import MarkdownContent from '../components/MarkdownContent.vue'

const props = defineProps<{ job: Job; editBusy: boolean; deleting: boolean }>()
const emit = defineEmits<{
  close: []
  view: [image: JobImage]
  edit: [image: JobImage]
  reuse: [job: Job]
  remove: [job: Job]
}>()

const index = ref(0)
const panel = ref<HTMLElement>()
watch(
  () => props.job.id,
  () => {
    index.value = 0
  },
)
const activeImage = computed(() => props.job.images[index.value] || props.job.images[0])

function duration(job: Job) {
  if (job.duration_seconds == null) return '—'
  const seconds = Math.round(job.duration_seconds)
  if (seconds < 60) return `${seconds} 秒`
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`
}

const pending = computed(() => props.job.status === 'queued' || props.job.status === 'running')

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') emit('close')
}
onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  document.body.style.overflow = 'hidden'
  panel.value?.focus()
})
onUnmounted(() => {
  document.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <div class="job-drawer-overlay" @click.self="$emit('close')">
    <aside
      ref="panel"
      class="job-drawer"
      role="dialog"
      aria-modal="true"
      aria-label="生成任务详情"
      tabindex="-1"
    >
      <header class="job-drawer-heading">
        <JobStatus :status="job.status" />
        <button class="icon-button" type="button" aria-label="关闭详情" @click="$emit('close')">
          <IconX aria-hidden="true" />
        </button>
      </header>
      <div class="job-drawer-body">
        <button
          v-if="activeImage"
          type="button"
          class="job-drawer-image"
          aria-label="放大预览当前图片"
          @click="$emit('view', activeImage)"
        >
          <img :src="activeImage.url" alt="AI 生成结果" />
          <span v-if="job.images.length > 1" class="job-drawer-count"
            >{{ index + 1 }} / {{ job.images.length }} 张</span
          >
        </button>
        <div v-else-if="pending" class="job-drawer-state" role="status">
          <IconLoader2 class="spinner" aria-hidden="true" />
          <p>{{ job.status === 'queued' ? '任务已进入队列' : '正在生成图片' }}</p>
        </div>
        <div v-else class="job-drawer-state">
          <JobFailureReason :error="job.error" />
        </div>
        <div v-if="job.images.length > 1" class="job-drawer-thumbs" aria-label="本次生成图片">
          <button
            v-for="(image, imageIndex) in job.images"
            :key="image.id"
            type="button"
            :aria-pressed="index === imageIndex"
            :aria-label="`查看第 ${imageIndex + 1} 张图片`"
            @click="index = imageIndex"
          >
            <img :src="image.url" alt="" loading="lazy" />
          </button>
        </div>
        <div v-if="job.images.length" class="job-drawer-actions">
          <button
            class="button secondary small"
            type="button"
            :disabled="editBusy"
            @click="activeImage && $emit('edit', activeImage)"
          >
            <IconEdit aria-hidden="true" />编辑此图
          </button>
          <a class="button secondary small" :href="activeImage?.download_url" download>
            <IconDownload aria-hidden="true" />下载此图
          </a>
        </div>
        <div class="job-drawer-prompt">
          <div class="history-detail-heading">
            <h3>完整提示词</h3>
            <button
              class="text-button"
              type="button"
              :disabled="editBusy"
              @click="$emit('reuse', job)"
            >
              <IconCopy aria-hidden="true" />复用提示词
            </button>
          </div>
          <MarkdownContent :content="job.prompt" />
        </div>
        <dl class="job-drawer-facts">
          <div>
            <dt>任务编号</dt>
            <dd class="task-identifier">{{ job.id }}</dd>
          </div>
          <div>
            <dt>请求尺寸</dt>
            <dd>{{ formatSize(job.size) }}</dd>
          </div>
          <div>
            <dt>生成耗时</dt>
            <dd>{{ duration(job) }}</dd>
          </div>
          <div>
            <dt>保留至</dt>
            <dd>{{ job.expires_at ? formatDate(job.expires_at) : '任务结束后计算' }}</dd>
          </div>
          <div>
            <dt>图像质量</dt>
            <dd>
              {{ { auto: '自动', low: '低', medium: '中', high: '高' }[job.quality || 'auto'] }}
            </dd>
          </div>
          <div>
            <dt>背景设置</dt>
            <dd>
              {{
                { auto: '默认', opaque: '不透明', transparent: '透明' }[job.background || 'auto']
              }}
            </dd>
          </div>
          <div>
            <dt>生成方式</dt>
            <dd>{{ job.has_reference ? '参考图生成' : '文生图' }}</dd>
          </div>
        </dl>
        <ol class="job-timeline" aria-label="任务时间">
          <li>
            <span class="timeline-dot"></span><strong>已提交</strong>
            <time :datetime="job.created_at">{{ formatDate(job.created_at) }}</time>
          </li>
          <li :class="{ 'is-pending': !job.started_at }">
            <span class="timeline-dot"></span>
            <strong>{{ job.started_at ? '开始生成' : '等待处理' }}</strong>
            <time v-if="job.started_at" :datetime="job.started_at">{{
              formatDate(job.started_at)
            }}</time>
          </li>
          <li :class="{ 'is-pending': !job.finished_at }">
            <span class="timeline-dot"></span>
            <strong>{{ job.finished_at ? '处理结束' : '等待结果' }}</strong>
            <time v-if="job.finished_at" :datetime="job.finished_at">{{
              formatDate(job.finished_at)
            }}</time>
          </li>
        </ol>
        <button
          class="job-drawer-remove text-button"
          type="button"
          :disabled="deleting || job.status === 'running'"
          :title="
            job.status === 'running' ? '任务正在生成，请等待结束后再删除。' : '删除记录及对应图片'
          "
          @click="$emit('remove', job)"
        >
          <IconTrash aria-hidden="true" />删除这条记录
        </button>
      </div>
    </aside>
  </div>
</template>
