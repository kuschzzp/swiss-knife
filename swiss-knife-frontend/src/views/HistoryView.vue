<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/**
 * 七日生成记录页面：图片瀑布流卡片 + 滚动加载 + 右侧详情抽屉。
 * 已加载任务只保存 ID 列表，任务最新状态来自应用任务缓存（后台轮询自动更新）。
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch, watchEffect } from 'vue'
import { useRouter } from 'vue-router'
import {
  IconCopy,
  IconClockHour4,
  IconDownload,
  IconEdit,
  IconHistory,
  IconLoader2,
  IconMaximize,
  IconPhoto,
  IconRefresh,
  IconTrash,
} from '@tabler/icons-vue'
import { api, formatDate } from '../api'
import type { Job, JobImage, JobPage } from '../api'
import { useStudio } from '../studio'
import JobStatus from '../components/JobStatus.vue'
import ImageViewer from '../components/ImageViewer.vue'
import { useImageEdit } from '../features/generation/useImageEdit'
import ImageEditConfirm from '../features/generation/ImageEditConfirm.vue'
import DeleteConfirmation from '../features/library/components/DeleteConfirmation.vue'
import { useJobDeletion } from '../features/generation/useJobDeletion'
import HistoryJobDrawer from './HistoryJobDrawer.vue'

const router = useRouter()
const studio = useStudio()
const { session, ready, jobs, draft, requireAccount, handleUnauthorized, upsertJob } = studio

const allIds = ref<string[]>([])
const nextPage = ref<number | null>(1)
const loadingMore = ref(false)
const rows = computed(() =>
  allIds.value.flatMap((id) => jobs.value.find((job) => job.id === id) || []),
)
const busy = computed(() => loadingMore.value && !rows.value.length)
const error = ref('')
const refresh = ref(0)
const preview = ref<JobImage | null>(null)
const previewTitle = ref('生成图片')
const imageEditError = ref('')
const {
  editBusy,
  pendingEdit,
  editImage: selectEditImage,
  cancelEditSelection,
} = useImageEdit(studio, imageEditError, () => router.push({ name: 'workspace' }))
function editImage(image: JobImage, confirmed = false) {
  preview.value = null
  return selectEditImage(image, confirmed)
}

const drawerJobId = ref<string | null>(null)
const drawerJob = computed(
  () => (drawerJobId.value && jobs.value.find((job) => job.id === drawerJobId.value)) || null,
)
watch(drawerJob, (job) => {
  // 任务被删除或账号切换后，抽屉失去展示对象即关闭。
  if (!job) drawerJobId.value = null
})
function openDrawer(job: Job) {
  drawerJobId.value = job.id
}

const sentinel = ref<HTMLElement>()
let observer: IntersectionObserver | undefined
let loadVersion = 0

async function loadMore() {
  if (loadingMore.value || nextPage.value === null || !session.value.user) return
  const request = ++loadVersion
  const number = nextPage.value
  loadingMore.value = true
  error.value = ''
  try {
    const result = await api<JobPage>(`jobs/?page=${number}`)
    if (request !== loadVersion) return
    result.items.forEach(upsertJob)
    allIds.value = [...allIds.value, ...result.items.map((item) => item.id)]
    nextPage.value = result.next_page
    // 内容不足一屏时哨兵仍在视口内，继续补足下一页。
    await nextTick()
    const element = sentinel.value
    if (element?.isConnected && element.getBoundingClientRect().top < window.innerHeight + 600) {
      void loadMore()
    }
  } catch (cause) {
    if (request === loadVersion) {
      handleUnauthorized(cause)
      error.value = (cause as Error).message
    }
  } finally {
    if (request === loadVersion) loadingMore.value = false
  }
}

watch(
  [refresh, () => session.value.user?.username],
  () => {
    loadVersion += 1
    allIds.value = []
    nextPage.value = 1
    drawerJobId.value = null
    error.value = ''
    if (session.value.user) void loadMore()
  },
  { immediate: true },
)
onMounted(() => {
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) void loadMore()
    },
    { rootMargin: '600px 0px' },
  )
  watchEffect(() => {
    const element = sentinel.value
    if (!element || !observer) return
    observer.disconnect()
    observer.observe(element)
  })
})
onUnmounted(() => {
  observer?.disconnect()
  loadVersion += 1
})

const pageFacts = computed(() => [
  { label: '个任务', value: rows.value.length },
  { label: '张图片', value: rows.value.reduce((count, job) => count + job.images.length, 0) },
  {
    label: '个进行中',
    value: rows.value.filter((job) => ['queued', 'running'].includes(job.status)).length,
  },
])

function summary(job: Job) {
  return (
    job.prompt
      .split('\n')
      .find((line) => line.trim())
      ?.replace(/^#{1,6}\s+/, '')
      .trim() || '图片生成任务'
  )
}

/** 复用历史任务文字并跳到对应结果，历史临时参考图不会自动恢复。 */
async function reuse(job: Job) {
  draft.prompt = job.prompt
  draft.templateRequiresReference = false
  drawerJobId.value = null
  await router.push({ name: 'workspace', params: { id: job.id } })
}

function view(job: Job, image: JobImage) {
  preview.value = image
  previewTitle.value = job.prompt
}

const toolbar = ref<HTMLElement>()
const { selectedDelete, deleting, deleteError, confirmDelete, remove } = useJobDeletion(
  studio,
  (job) => {
    allIds.value = allIds.value.filter((id) => id !== job.id)
    if (drawerJobId.value === job.id) drawerJobId.value = null
    if (job.images.some((image) => image.id === preview.value?.id)) preview.value = null
    // 删除后视口内若还有空间，继续补足下一页记录。
    void nextTick(() => {
      const element = sentinel.value
      if (element?.isConnected && element.getBoundingClientRect().top < window.innerHeight + 600) {
        void loadMore()
      }
    })
    // 被删除的触发按钮会消失，关闭确认框后把键盘焦点移到始终保留的记录工具栏。
    void nextTick(() => toolbar.value?.focus())
  },
)

useErrorToast(imageEditError)
useErrorToast(error)
</script>

<template>
  <section class="content-page page-section history-page" aria-labelledby="history-title">
    <header class="history-page-heading">
      <h1 class="sr-only" id="history-title">生成记录</h1>
      <div ref="toolbar" class="page-toolbar" role="group" aria-label="生成记录操作" tabindex="-1">
        <span class="retention-chip"><IconClockHour4 aria-hidden="true" />保留7天</span>
        <span class="history-overview" aria-label="当前已加载任务统计">
          <span v-for="fact in pageFacts" :key="fact.label"
            ><strong>{{ fact.value }}</strong> {{ fact.label }}</span
          >
        </span>
        <button
          class="button secondary"
          type="button"
          :disabled="loadingMore || !session.user"
          @click="refresh++"
        >
          <IconRefresh aria-hidden="true" />刷新
        </button>
      </div>
    </header>

    <div v-if="!ready || busy" class="page-state" role="status">
      <IconLoader2 class="spinner" /> 正在加载生成记录
    </div>
    <div v-else-if="!session.user" class="page-state">
      <IconHistory />
      <p>登录后查看你的生成记录。</p>
      <button class="button outline" type="button" @click="requireAccount">登录</button>
    </div>
    <div v-else-if="error" class="page-state">
      <button class="button outline" type="button" @click="refresh++">重新加载</button>
    </div>
    <div v-else-if="!rows.length" class="page-state">
      <IconHistory aria-hidden="true" />
      <p>暂无生成记录，去创作台生成第一张图片吧。</p>
    </div>
    <template v-else>
      <div class="history-grid">
        <article
          v-for="(item, index) in rows"
          :key="item.id"
          class="history-card catalog-entry"
          :style="{ '--entry-delay': `${Math.min(index, 8) * 25}ms` }"
        >
          <div
            class="history-card-cover"
            :class="{ 'is-empty': !item.images.length }"
            role="button"
            tabindex="0"
            :aria-label="`打开任务详情：${summary(item)}`"
            @click="openDrawer(item)"
            @keydown.enter.prevent="openDrawer(item)"
          >
            <img v-if="item.images.length" :src="item.images[0].url" alt="" loading="lazy" />
            <span v-else class="history-card-placeholder"><IconPhoto aria-hidden="true" /></span>
            <JobStatus class="history-card-status" :status="item.status" />
            <span v-if="item.images.length > 1" class="history-card-count"
              >{{ item.images.length }} 张</span
            >
            <div class="history-card-actions" @click.stop>
              <button
                v-if="item.images.length"
                type="button"
                aria-label="放大预览"
                title="放大预览"
                @click="view(item, item.images[0])"
              >
                <IconMaximize aria-hidden="true" />
              </button>
              <button
                v-if="item.images.length"
                type="button"
                aria-label="编辑图片"
                title="编辑图片"
                :disabled="editBusy"
                @click="editImage(item.images[0])"
              >
                <IconEdit aria-hidden="true" />
              </button>
              <a
                v-if="item.images.length === 1"
                :href="item.images[0].download_url"
                download
                aria-label="下载原图"
                title="下载原图"
              >
                <IconDownload aria-hidden="true" />
              </a>
              <button
                type="button"
                :aria-label="
                  item.status === 'failed' || item.status === 'uncertain'
                    ? '重新创作'
                    : '复用提示词'
                "
                :title="
                  item.status === 'failed' || item.status === 'uncertain'
                    ? '重新创作'
                    : '复用提示词'
                "
                @click="reuse(item)"
              >
                <IconCopy
                  v-if="item.status !== 'failed' && item.status !== 'uncertain'"
                  aria-hidden="true"
                />
                <IconRefresh v-else aria-hidden="true" />
              </button>
              <button
                type="button"
                aria-label="删除生成记录"
                title="删除记录及对应图片"
                :disabled="deleting || item.status === 'running'"
                @click="confirmDelete(item)"
              >
                <IconTrash aria-hidden="true" />
              </button>
            </div>
          </div>
          <div class="history-card-copy">
            <button class="history-card-title" type="button" @click="openDrawer(item)">
              {{ summary(item) }}
            </button>
            <p class="history-card-meta">
              {{ formatDate(item.created_at) }} · {{ item.model_name }} ·
              {{ item.has_reference ? '参考图生成' : '文生图' }}
            </p>
            <p
              v-if="item.status === 'failed' || item.status === 'uncertain'"
              class="history-card-error"
            >
              {{ item.error || '生成失败，可重新创作。' }}
            </p>
          </div>
        </article>
      </div>
      <div v-if="nextPage" ref="sentinel" class="history-sentinel" :aria-busy="loadingMore">
        <span v-if="loadingMore" class="history-sentinel-loading" role="status">
          <IconLoader2 aria-hidden="true" />正在加载更多…
        </span>
      </div>
      <p v-else class="history-end" aria-live="polite">已加载全部 {{ rows.length }} 个任务</p>
    </template>
    <HistoryJobDrawer
      v-if="drawerJob"
      :job="drawerJob"
      :edit-busy="editBusy"
      :deleting="deleting"
      @close="drawerJobId = null"
      @view="(image) => drawerJob && view(drawerJob, image)"
      @edit="editImage($event)"
      @reuse="reuse"
      @remove="confirmDelete"
    />
    <ImageEditConfirm
      v-if="pendingEdit && session.user"
      :busy="editBusy"
      :error="imageEditError"
      @close="cancelEditSelection"
      @confirm="pendingEdit && editImage(pendingEdit, true)"
    />
    <DeleteConfirmation
      v-if="selectedDelete && session.user"
      :name="summary(selectedDelete).slice(0, 60)"
      :description="
        selectedDelete.status === 'queued'
          ? '将取消排队任务并释放预留额度，同时永久删除这条记录及其参考图。此操作无法撤销。'
          : `将永久删除这条记录、对应的 ${selectedDelete.images.length} 张生成图片及保留的参考图。此操作无法撤销。`
      "
      :busy="deleting"
      :error="deleteError"
      @close="!deleting && (selectedDelete = null)"
      @confirm="remove"
    />
    <ImageViewer
      :url="preview?.url || null"
      :download="preview?.download_url"
      :label="previewTitle"
      :editable="!!preview"
      :edit-busy="editBusy"
      @edit="preview && editImage(preview)"
      @close="preview = null"
    />
  </section>
</template>
