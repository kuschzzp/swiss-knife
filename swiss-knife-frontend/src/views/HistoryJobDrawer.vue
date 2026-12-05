<script setup lang="ts">
/**
 * 生成记录详情弹窗：集中展示单任务的图片走马灯、完整提示词、参数事实与时间线。
 * 基于 ElDialog，关闭按钮为右上角裸 X；组件不直接执行网络请求。
 */
import { computed, onMounted, ref, useId, watch } from 'vue'
import {
  IconChevronLeft,
  IconChevronRight,
  IconCopy,
  IconDownload,
  IconEdit,
  IconLoader2,
  IconTrash,
} from '@tabler/icons-vue'
import { formatSize } from '../api'
import { usageSummary } from '../domain/usage'
import type { Job, JobImage } from '../api'
import JobStatus from '../components/JobStatus.vue'
import JobFailureReason from '../components/JobFailureReason.vue'
import MarkdownContent from '../components/MarkdownContent.vue'
import StudioDialog from '../components/StudioDialog.vue'

const props = defineProps<{ job: Job; editBusy: boolean; deleting: boolean }>()
const emit = defineEmits<{
  close: []
  view: [image: JobImage]
  edit: [image: JobImage]
  reuse: [job: Job]
  remove: [job: Job]
}>()

const index = ref(0)
const visible = ref(false)
const titleId = `history-job-title-${useId()}`
let opener: HTMLElement | null = null
watch(
  () => props.job.id,
  () => {
    index.value = 0
  },
)
watch(
  () => props.job.images.length,
  (count) => {
    if (count === 0 || index.value >= count) index.value = Math.max(0, count - 1)
  },
)
const activeImage = computed(() => props.job.images[index.value] || props.job.images[0])

function selectImage(imageIndex: number) {
  const imageCount = props.job.images.length
  if (imageCount > 0) index.value = (imageIndex + imageCount) % imageCount
}

function duration(job: Job) {
  if (job.duration_seconds == null) return '—'
  const seconds = Math.round(job.duration_seconds)
  if (seconds < 60) return `${seconds} 秒`
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`
}

const pending = computed(() => props.job.status === 'queued' || props.job.status === 'running')

onMounted(() => {
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  visible.value = true
})
function handleClose() {
  visible.value = false
  emit('close')
  opener?.focus()
}
</script>

<template>
  <StudioDialog
    append-to-body
    v-model="visible"
    class="task-detail-dialog"
    width="960px"
    align-center
    :aria-labelledby="titleId"
    @close="handleClose"
  >
    <template #header>
      <div class="job-drawer-title">
        <div class="job-detail-heading">
          <h2 :id="titleId">生成任务详情</h2>
          <p>{{ job.model_name }} · {{ job.images.length }} 张结果</p>
        </div>
        <JobStatus :status="job.status" />
      </div>
    </template>
    <div class="job-drawer-body">
      <div class="job-detail-preview">
        <h3 class="job-detail-section-title">生成结果</h3>
        <section
          v-if="activeImage"
          class="job-image-carousel"
          role="region"
          aria-roledescription="走马灯"
          aria-label="生成图片"
          tabindex="0"
          @keydown.left.prevent="selectImage(index - 1)"
          @keydown.right.prevent="selectImage(index + 1)"
        >
          <div class="job-image-carousel-stage" aria-live="polite" aria-atomic="true">
            <Transition name="job-carousel-fade" mode="out-in">
              <ElButton
                link
                :key="activeImage.id"
                class="studio-action job-drawer-image"
                :aria-label="`放大预览第 ${index + 1} 张图片，共 ${job.images.length} 张`"
                @click="$emit('view', activeImage)"
              >
                <img :src="activeImage.url" :alt="`第 ${index + 1} 张生成结果`" />
              </ElButton>
            </Transition>
            <ElButton
              link
              v-if="job.images.length > 1"
              class="studio-action job-carousel-arrow job-carousel-previous"
              aria-label="上一张图片"
              @click="selectImage(index - 1)"
            >
              <IconChevronLeft aria-hidden="true" />
            </ElButton>
            <ElButton
              link
              v-if="job.images.length > 1"
              class="studio-action job-carousel-arrow job-carousel-next"
              aria-label="下一张图片"
              @click="selectImage(index + 1)"
            >
              <IconChevronRight aria-hidden="true" />
            </ElButton>
          </div>
          <div v-if="job.images.length > 1" class="job-carousel-controls">
            <div class="job-carousel-indicators" role="group" aria-label="选择生成图片">
              <ElButton
                link
                class="studio-action"
                v-for="(image, imageIndex) in job.images"
                :key="image.id"
                :class="{ 'is-active': index === imageIndex }"
                :aria-current="index === imageIndex ? 'true' : undefined"
                :aria-label="`显示第 ${imageIndex + 1} 张图片`"
                @click="selectImage(imageIndex)"
              />
            </div>
            <span class="job-carousel-position">{{ index + 1 }} / {{ job.images.length }}</span>
          </div>
        </section>
        <div v-else-if="pending" class="job-drawer-state" role="status">
          <IconLoader2 class="spinner" aria-hidden="true" />
          <p>{{ job.status === 'queued' ? '任务已进入队列' : '正在生成图片' }}</p>
        </div>
        <div v-else class="job-drawer-state">
          <JobFailureReason :error="job.error" />
        </div>
        <div v-if="job.images.length" class="job-drawer-actions">
          <ElButton
            size="small"
            :disabled="editBusy"
            @click="activeImage && $emit('edit', activeImage)"
          >
            <IconEdit aria-hidden="true" />编辑此图
          </ElButton>
          <a
            class="el-button el-button--default el-button--small"
            :href="activeImage?.download_url"
            download
          >
            <IconDownload aria-hidden="true" />下载此图
          </a>
        </div>
      </div>
      <div class="job-detail-information">
        <div class="job-drawer-prompt">
          <div class="history-detail-heading">
            <h3>完整提示词</h3>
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
            <dd><StudioTime :value="job.expires_at" placeholder="任务结束后计算" /></dd>
          </div>
          <div>
            <dt>图像质量</dt>
            <dd>
              {{
                {
                  auto: '自动',
                  low: '低',
                  medium: '中',
                  high: '高',
                  xhigh: '超高',
                  max: '最高',
                }[job.quality || 'auto']
              }}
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
          <div v-if="usageSummary(job.usage)">
            <dt>上游用量</dt>
            <dd>{{ usageSummary(job.usage) }}</dd>
          </div>
        </dl>
        <ol class="job-timeline" aria-label="任务时间">
          <li>
            <span class="timeline-dot"></span><strong>已提交</strong>
            <StudioTime :value="job.created_at" />
          </li>
          <li :class="{ 'is-pending': !job.started_at }">
            <span class="timeline-dot"></span>
            <strong>{{ job.started_at ? '开始生成' : '等待处理' }}</strong>
            <StudioTime v-if="job.started_at" :value="job.started_at" />
          </li>
          <li :class="{ 'is-pending': !job.finished_at }">
            <span class="timeline-dot"></span>
            <strong>{{ job.finished_at ? '处理结束' : '等待结果' }}</strong>
            <StudioTime v-if="job.finished_at" :value="job.finished_at" />
          </li>
        </ol>
      </div>
    </div>
    <template #footer>
      <div class="job-detail-footer">
        <ElButton
          link
          type="danger"
          :disabled="deleting || job.status === 'running'"
          :title="
            job.status === 'running' ? '任务正在生成，请等待结束后再删除。' : '删除记录及对应图片'
          "
          @click="$emit('remove', job)"
        >
          <IconTrash aria-hidden="true" />删除这条记录
        </ElButton>
        <div>
          <ElButton @click="handleClose">关闭</ElButton>
          <ElButton type="primary" :disabled="editBusy" @click="$emit('reuse', job)">
            <IconCopy aria-hidden="true" />复用提示词
          </ElButton>
        </div>
      </div>
    </template>
  </StudioDialog>
</template>
