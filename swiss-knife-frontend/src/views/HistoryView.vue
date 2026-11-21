<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/**
 * 七日生成记录页面：路由保存分页，应用任务缓存提供轮询后的最新状态。
 * 页面只保存当前页任务ID，避免额外维护一份会与轮询结果不同步的任务副本。
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  IconArrowLeft,
  IconArrowRight,
  IconChevronDown,
  IconClockHour4,
  IconDownload,
  IconEdit,
  IconHistory,
  IconLoader2,
  IconPhoto,
  IconCopy,
  IconRefresh,
  IconTrash,
} from '@tabler/icons-vue'
import { api, formatDate, formatSize } from '../api'
import type { Job, JobImage, JobPage } from '../api'
import { useStudio } from '../studio'
import JobStatus from '../components/JobStatus.vue'
import JobFailureReason from '../components/JobFailureReason.vue'
import ImageViewer from '../components/ImageViewer.vue'
import MarkdownContent from '../components/MarkdownContent.vue'
import { useImageEdit } from '../features/generation/useImageEdit'
import ImageEditConfirm from '../features/generation/ImageEditConfirm.vue'
import DeleteConfirmation from '../features/library/components/DeleteConfirmation.vue'
import { useJobDeletion } from '../features/generation/useJobDeletion'

const route = useRoute()
const router = useRouter()
const studio = useStudio()
const { session, ready, jobs, draft, requireAccount, handleUnauthorized, upsertJob } = studio
const page = computed(() => {
  const value = Number(route.query.page)
  return Number.isSafeInteger(value) && value > 0 ? value : 1
})
const ids = ref<string[]>([])
const nextPage = ref<number | null>(null)
const rows = computed(() =>
  ids.value.flatMap((id) => jobs.value.find((job) => job.id === id) || []),
)
const busy = ref(false)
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
watch(
  () => session.value.user,
  () => {
    preview.value = null
    previewTitle.value = '生成图片'
    imageEditError.value = ''
  },
)
const expanded = ref<string | null>(null)
const toolbar = ref<HTMLElement>()
const { selectedDelete, deleting, deleteError, confirmDelete, remove } = useJobDeletion(
  studio,
  (job) => {
    ids.value = ids.value.filter((id) => id !== job.id)
    if (expanded.value === job.id) expanded.value = null
    if (job.images.some((image) => image.id === preview.value?.id)) preview.value = null
    // 删除末页最后一条时回上一页；其他情况重载本页补足记录并更新下一页入口。
    if (!rows.value.length && page.value > 1) {
      void router.replace(changePage(page.value - 1)).catch(() => {
        error.value = '记录已删除，请刷新生成记录。'
      })
    } else refresh.value++
    // 被删除的触发按钮会消失，关闭确认框后把键盘焦点移到始终保留的记录工具栏。
    void nextTick(() => toolbar.value?.focus())
  },
)
const pageFacts = computed(() => [
  { label: '本页任务', value: rows.value.length },
  { label: '已生成图片', value: rows.value.reduce((count, job) => count + job.images.length, 0) },
  {
    label: '进行中',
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

function duration(job: Job) {
  if (job.duration_seconds == null) return '—'
  const seconds = Math.round(job.duration_seconds)
  if (seconds < 60) return `${seconds} 秒`
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`
}

watch(
  [page, () => session.value.user?.username, refresh],
  async ([number, user], _, onCleanup) => {
    let ignored = false
    onCleanup(() => {
      ignored = true
    })
    ids.value = []
    nextPage.value = null
    error.value = ''
    expanded.value = null
    busy.value = false
    if (!user) return
    busy.value = true
    try {
      const result = await api<JobPage>(`jobs/?page=${number}`)
      if (!ignored) {
        result.items.forEach(upsertJob)
        ids.value = result.items.map((item) => item.id)
        nextPage.value = result.next_page
      }
    } catch (cause) {
      if (!ignored) {
        handleUnauthorized(cause)
        error.value = (cause as Error).message
      }
    } finally {
      if (!ignored) busy.value = false
    }
  },
  { immediate: true },
)

/** 复用历史任务文字并跳到对应结果，历史临时参考图不会自动恢复。 */
async function reuse(job: Job) {
  draft.prompt = job.prompt
  draft.templateRequiresReference = false
  await router.push({ name: 'workspace', params: { id: job.id } })
}

function view(job: Job, image: JobImage) {
  preview.value = image
  previewTitle.value = job.prompt
}

function changePage(number: number) {
  return { name: 'history', query: number === 1 ? {} : { page: number } }
}

useErrorToast(imageEditError)
useErrorToast(error)
</script>

<template>
  <section class="content-page page-section history-page" aria-labelledby="history-title">
    <header class="history-page-heading">
      <h1 class="sr-only" id="history-title">生成记录</h1>
      <div ref="toolbar" class="page-toolbar" role="group" aria-label="生成记录操作" tabindex="-1">
        <span class="retention-chip"><IconClockHour4 aria-hidden="true" />保留7天</span>
        <button
          class="button secondary"
          type="button"
          :disabled="busy || !session.user"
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
      <p>这一页暂无生成记录。</p>
    </div>
    <template v-else>
      <div class="history-overview" aria-label="当前页任务统计">
        <span v-for="fact in pageFacts" :key="fact.label"
          ><strong>{{ fact.value }}</strong> {{ fact.label }}</span
        >
      </div>
      <div class="history-list">
        <article
          v-for="(item, index) in rows"
          :key="item.id"
          class="history-card catalog-entry"
          :style="{ '--entry-delay': `${Math.min(index, 7) * 30}ms` }"
          :class="{ 'is-open': expanded === item.id }"
        >
          <div class="history-row">
            <div class="history-visual">
              <button
                v-if="item.images.length"
                type="button"
                class="history-cover"
                :aria-label="`预览生成图片：${item.prompt}`"
                @click="view(item, item.images[0])"
              >
                <img :src="item.images[0].url" alt="" loading="lazy" />
              </button>
              <div v-else class="history-cover history-placeholder">
                <IconPhoto aria-hidden="true" />
              </div>
            </div>
            <div class="history-text">
              <h2 :title="item.prompt">{{ summary(item) }}</h2>
              <div class="history-meta">
                <JobStatus :status="item.status" />
                <span>{{ formatDate(item.created_at) }}</span><span>{{ item.model_name }}</span>
                <span>{{ item.has_reference ? '参考图生成' : '文生图' }}</span>
                <span>{{ item.images.length }} / {{ item.count }} 张</span>
              </div>
              <JobFailureReason
                v-if="item.status === 'failed' || item.status === 'uncertain'"
                :error="item.error"
              />
            </div>
            <div class="history-actions">
              <button
                class="button quiet small"
                type="button"
                :aria-expanded="expanded === item.id"
                :aria-controls="`history-detail-${item.id}`"
                @click="expanded = expanded === item.id ? null : item.id"
              >
                任务详情
                <IconChevronDown
                  :class="{ 'chevron-up': expanded === item.id }"
                  aria-hidden="true"
                />
              </button>
              <button class="button quiet small" type="button" @click="reuse(item)">
                <IconRefresh
                  v-if="item.status === 'failed' || item.status === 'uncertain'"
                /><IconCopy v-else />
                {{
                  item.status === 'failed' || item.status === 'uncertain'
                    ? '重新创作'
                    : '复用提示词'
                }}
              </button>
              <button
                v-if="item.images.length"
                class="button outline small"
                type="button"
                :disabled="editBusy"
                @click="editImage(item.images[0])"
              >
                <IconEdit />编辑图片
              </button>
              <a
                v-if="item.images.length === 1"
                class="button outline small"
                :href="item.images[0].download_url"
                download
                ><IconDownload /> 下载原图</a
              >
              <button
                class="button quiet small history-delete"
                type="button"
                :disabled="deleting || item.status === 'running'"
                :aria-label="`删除生成记录：${summary(item)}`"
                :title="
                  item.status === 'running'
                    ? '任务正在生成，请等待结束后再删除。'
                    : '删除记录及对应图片'
                "
                @click="confirmDelete(item)"
              >
                <IconTrash aria-hidden="true" />删除
              </button>
            </div>
          </div>
          <Transition name="panel-reveal">
            <div
              v-if="expanded === item.id"
              :id="`history-detail-${item.id}`"
              class="history-details"
            >
              <dl class="history-facts">
                <div>
                  <dt>任务编号</dt>
                  <dd class="task-identifier">{{ item.id }}</dd>
                </div>
                <div>
                  <dt>请求尺寸</dt>
                  <dd>{{ formatSize(item.size) }}</dd>
                </div>
                <div>
                  <dt>生成耗时</dt>
                  <dd>{{ duration(item) }}</dd>
                </div>
                <div>
                  <dt>保留至</dt>
                  <dd>{{ item.expires_at ? formatDate(item.expires_at) : '任务结束后计算' }}</dd>
                </div>
                <div>
                  <dt>图像质量</dt>
                  <dd>
                    {{
                      { auto: '自动', low: '低', medium: '中', high: '高' }[item.quality || 'auto']
                    }}
                  </dd>
                </div>
                <div>
                  <dt>背景设置</dt>
                  <dd>
                    {{
                      { auto: '默认', opaque: '不透明', transparent: '透明' }[
                        item.background || 'auto'
                      ]
                    }}
                  </dd>
                </div>
              </dl>
              <ol class="job-timeline" aria-label="任务时间">
                <li>
                  <span class="timeline-dot"></span><strong>已提交</strong
                  ><time :datetime="item.created_at">{{ formatDate(item.created_at) }}</time>
                </li>
                <li :class="{ 'is-pending': !item.started_at }">
                  <span class="timeline-dot"></span
                  ><strong>{{ item.started_at ? '开始生成' : '等待处理' }}</strong
                  ><time v-if="item.started_at" :datetime="item.started_at">{{
                    formatDate(item.started_at)
                  }}</time>
                </li>
                <li :class="{ 'is-pending': !item.finished_at }">
                  <span class="timeline-dot"></span
                  ><strong>{{ item.finished_at ? '处理结束' : '等待结果' }}</strong
                  ><time v-if="item.finished_at" :datetime="item.finished_at">{{
                    formatDate(item.finished_at)
                  }}</time>
                </li>
              </ol>
              <div class="history-prompt">
                <div class="history-detail-heading">
                  <h3>完整提示词</h3>
                  <RouterLink
                    class="text-button"
                    :to="{ name: 'workspace', params: { id: item.id } }"
                    >在创作台打开 <IconArrowRight aria-hidden="true"
                  /></RouterLink>
                </div>
                <MarkdownContent :content="item.prompt" />
              </div>
              <div v-if="item.images.length > 1" class="history-gallery" aria-label="本次生成图片">
                <div v-for="(image, imageIndex) in item.images" :key="image.id">
                  <button
                    type="button"
                    :aria-label="`预览第 ${imageIndex + 1} 张图片`"
                    @click="view(item, image)"
                  >
                    <img :src="image.url" :alt="`第 ${imageIndex + 1} 张生成图片`" loading="lazy" />
                  </button>
                  <a class="text-button" :href="image.download_url" download
                    ><IconDownload aria-hidden="true" /> 下载第 {{ imageIndex + 1 }} 张</a
                  >
                  <button
                    class="text-button"
                    type="button"
                    :disabled="editBusy"
                    @click="editImage(image)"
                  >
                    <IconEdit aria-hidden="true" />编辑第 {{ imageIndex + 1 }} 张图片
                  </button>
                </div>
              </div>
            </div>
          </Transition>
        </article>
      </div>
    </template>
    <nav v-if="session.user && (page > 1 || nextPage)" class="pagination" aria-label="生成记录分页">
      <RouterLink v-if="page > 1" class="button secondary small" :to="changePage(page - 1)"
        ><IconArrowLeft /> 上一页</RouterLink
      >
      <span>第 {{ page }} 页</span>
      <RouterLink v-if="nextPage" class="button secondary small" :to="changePage(nextPage)"
        >下一页 <IconArrowRight
      /></RouterLink>
    </nav>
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

<style scoped>
.history-delete:not(:disabled) {
  color: #b73750;
}
.history-gallery button.text-button {
  width: auto;
  aspect-ratio: auto;
  overflow: visible;
  border: 0;
  border-radius: 0;
  background: transparent;
  cursor: pointer;
}
</style>
