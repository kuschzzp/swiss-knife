<script setup lang="ts">
import { computed, nextTick, onUnmounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  IconClockHour4,
  IconChevronDown,
  IconCopy,
  IconDownload,
  IconEdit,
  IconHistory,
  IconLoader2,
  IconPhoto,
  IconRefresh,
  IconSearch,
  IconTrash,
} from '@tabler/icons-vue'
import { api, statusFilterOptions, statusLabels } from '../api'
import type { Job, JobImage, JobPage, JobStatus as Status } from '../api'
import DateRangePicker from '../components/DateRangePicker.vue'
import ImageViewer from '../components/ImageViewer.vue'
import JobStatus from '../components/JobStatus.vue'
import LibraryDialog from '../features/library/components/LibraryDialog.vue'
import StudioSelect from '../components/StudioSelect.vue'
import ImageEditConfirm from '../features/generation/ImageEditConfirm.vue'
import { useImageEdit } from '../features/generation/useImageEdit'
import {
  historyListQuery,
  normalizeHistoryTotal,
  previousHistoryPage,
} from '../features/generation/historyList.ts'
import { useJobDeletion } from '../features/generation/useJobDeletion'
import DeleteConfirmation from '../features/library/components/DeleteConfirmation.vue'
import { useErrorToast } from '../shared/useErrorToast'
import { useStudio } from '../studio'
import HistoryJobDrawer from './HistoryJobDrawer.vue'

const router = useRouter()
const studio = useStudio()
const {
  session,
  ready,
  jobs,
  draft,
  requireAccount,
  handleUnauthorized,
  upsertJob,
  identityVersion,
} = studio

const emptyFilters = { q: '', status: '' as Status | '', created_from: '', created_to: '' }
const filters = reactive({ ...emptyFilters })
const appliedFilters = ref({ ...emptyFilters })
const statusOptions = statusFilterOptions
const activeFilters = computed(() => {
  const { q, status, created_from, created_to } = appliedFilters.value
  return [
    q && `关键词：${q}`,
    status && `状态：${statusLabels[status]}`,
    (created_from || created_to) && `日期：${created_from || '不限'} 至 ${created_to || '不限'}`,
  ].filter(Boolean)
})
const pagination = ref<Omit<JobPage, 'items'> | null>(null)
const pageIds = ref<string[]>([])
const rows = computed(() => {
  // 保留服务端返回的当前页和顺序；状态筛选下隐藏已经离开筛选范围的轮询记录。
  const byId = new Map(jobs.value.map((job) => [job.id, job]))
  const status = appliedFilters.value.status
  return pageIds.value.flatMap((id) => {
    const job = byId.get(id)
    return job &&
      (!status || job.status === status || (status === 'failed' && job.status === 'uncertain'))
      ? [job]
      : []
  })
})
const totalTasks = computed(() => normalizeHistoryTotal(pagination.value?.total, rows.value.length))
const pageCount = computed(() =>
  pagination.value ? Math.max(1, Math.ceil(totalTasks.value / pagination.value.page_size)) : 1,
)
const loading = ref(false)
const error = ref('')
const toolbar = ref<HTMLElement>()
const preview = ref<JobImage | null>(null)
const previewTitle = ref('生成图片')
const previewShowTitle = ref(true)
const previewOpenInNewTab = ref(false)
const previewActions = ref(true)
const failureJob = ref<Job | null>(null)
const imageEditError = ref('')
const detailJobId = ref<string | null>(null)
const detailJob = computed(() => jobs.value.find((job) => job.id === detailJobId.value) || null)
let detailTrigger: HTMLElement | null = null
let moreDeleteId: string | null = null
let loadVersion = 0
let requestedPage = 1

async function loadPage(page: number) {
  if (!session.value.user) return
  const request = ++loadVersion
  const identity = identityVersion()
  const isCurrent = () => request === loadVersion && identity === identityVersion()
  requestedPage = page
  loading.value = true
  error.value = ''
  try {
    const { items, ...result } = await api<JobPage>(
      `jobs/?${historyListQuery(page, appliedFilters.value)}`,
    )
    if (!isCurrent()) return
    const normalizedTotal = normalizeHistoryTotal(result.total, items.length)
    if (!items.length && page > 1) {
      await loadPage(previousHistoryPage(page, normalizedTotal, result.page_size))
      return
    }
    items.forEach(upsertJob)
    pageIds.value = items.map((item) => item.id)
    pagination.value = { ...result, total: normalizedTotal }
  } catch (cause) {
    if (!isCurrent()) return
    handleUnauthorized(cause)
    if (isCurrent()) error.value = (cause as Error).message
  } finally {
    if (isCurrent()) loading.value = false
  }
}

function applyFilters() {
  appliedFilters.value = { ...filters, q: filters.q.trim() }
  pagination.value = null
  pageIds.value = []
  void loadPage(1)
}

function clearFilters() {
  Object.assign(filters, emptyFilters)
  applyFilters()
}

watch(
  () => session.value.user?.username,
  (username) => {
    loadVersion++
    loading.value = false
    error.value = ''
    pagination.value = null
    pageIds.value = []
    detailJobId.value = null
    preview.value = null
    failureJob.value = null
    Object.assign(filters, emptyFilters)
    appliedFilters.value = { ...emptyFilters }
    if (username) void loadPage(1)
  },
  { immediate: true },
)
onUnmounted(() => loadVersion++)

function openDetail(job: Job, event: MouseEvent) {
  detailTrigger = event.currentTarget as HTMLElement
  detailJobId.value = job.id
}

watch(
  () => !!detailJob.value,
  (visible) => {
    if (visible) return
    detailJobId.value = null
    const trigger = detailTrigger
    detailTrigger = null
    if (!selectedDelete.value && !pendingEdit.value && !preview.value) {
      ;(trigger?.isConnected ? trigger : toolbar.value)?.focus({ preventScroll: true })
    }
  },
  { flush: 'post' },
)
watch(
  [() => rows.value.length, pageIds],
  ([count, ids], [previous, previousIds]) => {
    // 同页任务删除或过期，且状态筛选结果减少时，刷新服务端总量和页边界。
    if (
      ids === previousIds &&
      count < previous &&
      pagination.value &&
      !loading.value &&
      !error.value
    ) {
      void loadPage(pagination.value.page)
    }
  },
  { flush: 'post' },
)
const { editBusy, pendingEdit, editImage, cancelEditSelection } = useImageEdit(
  studio,
  imageEditError,
  () => router.push({ name: 'workspace' }),
)

function summary(job: Job) {
  return (
    job.prompt
      .split('\n')
      .find((line) => line.trim())
      ?.replace(/^#{1,6}\s+/, '')
      .trim() || '图片生成任务'
  )
}

async function reuse(job: Job) {
  draft.prompt = job.prompt
  draft.templateRequiresReference = false
  detailJobId.value = null
  await router.push({ name: 'workspace', params: { id: job.id } })
}

function view(job: Job, image: JobImage, imageOnly = false) {
  preview.value = image
  previewTitle.value = imageOnly ? '生成图片' : job.prompt
  previewShowTitle.value = !imageOnly
  previewOpenInNewTab.value = imageOnly
  previewActions.value = !imageOnly
}

const { selectedDelete, deleting, deleteError, confirmDelete, remove } = useJobDeletion(
  studio,
  (job) => {
    moreDeleteId = null
    if (detailJobId.value === job.id) detailJobId.value = null
    if (job.images.some((image) => image.id === preview.value?.id)) preview.value = null
    void loadPage(requestedPage)
    void nextTick(() => toolbar.value?.focus())
  },
)

function rowCommand(job: Job, command: string) {
  if (command === 'reuse') void reuse(job)
  else if (command === 'delete') {
    moreDeleteId = job.id
    confirmDelete(job)
  }
}
async function cancelDelete() {
  if (deleting.value) return
  selectedDelete.value = null
  const id = moreDeleteId
  moreDeleteId = null
  if (!id) return
  await nextTick()
  document
    .querySelector<HTMLElement>(`[data-history-actions="${id}"] .history-more-trigger`)
    ?.focus({ preventScroll: true })
}

useErrorToast(imageEditError)
</script>

<template>
  <section class="content-page page-section history-page" aria-labelledby="history-title">
    <header class="history-page-heading">
      <h1 id="history-title">生成记录</h1>
      <div
        ref="toolbar"
        class="history-toolbar"
        role="group"
        aria-label="生成记录操作"
        tabindex="-1"
      >
        <span class="retention-chip"><IconClockHour4 aria-hidden="true" />保留 7 天</span>
        <ElButton :disabled="loading || !session.user" @click="loadPage(requestedPage)">
          <IconRefresh aria-hidden="true" />刷新
        </ElButton>
      </div>
    </header>

    <div v-if="!ready" class="page-state" role="status">
      <IconLoader2 class="spinner" aria-hidden="true" />正在加载生成记录
    </div>
    <div v-else-if="!session.user" class="page-state">
      <IconHistory aria-hidden="true" />
      <h2>生成记录</h2>
      <p>登录后查看你的生成记录。</p>
      <ElButton @click="requireAccount">登录</ElButton>
    </div>
    <template v-else>
      <StudioForm class="history-filters" aria-label="任务筛选" @submit="applyFilters">
        <ElInput
          class="history-search-field"
          :prefix-icon="IconSearch"
          clearable
          aria-label="搜索任务"
          v-model="filters.q"
          type="search"
          maxlength="200"
          placeholder="搜索提示词、模型或完整任务 ID"
        />
        <StudioSelect
          id="history-status"
          label="任务状态"
          placeholder="全部状态"
          :model-value="filters.status"
          :options="statusOptions"
          @update:model-value="filters.status = $event as Status | ''"
        />
        <DateRangePicker v-model:start="filters.created_from" v-model:end="filters.created_to" />
        <div class="history-filter-actions">
          <ElButton type="primary" native-type="submit">筛选</ElButton>
          <ElButton @click="clearFilters">重置</ElButton>
        </div>
      </StudioForm>

      <div class="history-results-summary" aria-live="polite">
        <span>
          <strong v-if="pagination">共 {{ totalTasks }} 条任务</strong>
          <strong v-else>任务列表</strong>
          <span v-if="activeFilters.length" class="history-applied">{{
            activeFilters.join(' · ')
          }}</span>
        </span>
        <span>北京时间</span>
      </div>

      <div :aria-busy="loading">
        <div v-if="loading" class="page-state" role="status">
          <IconLoader2 class="spinner" aria-hidden="true" />正在加载生成记录
        </div>
        <div v-else-if="error" class="page-state">
          <p role="alert">{{ error }}</p>
          <ElButton @click="loadPage(requestedPage)"> 重新加载 </ElButton>
        </div>
        <div v-else-if="!rows.length" class="page-state">
          <IconHistory aria-hidden="true" />
          <p>{{ activeFilters.length ? '没有符合筛选条件的记录。' : '暂无生成记录。' }}</p>
          <ElButton v-if="activeFilters.length" @click="clearFilters"> 清除筛选 </ElButton>
          <RouterLink v-else class="button outline" :to="{ name: 'workspace' }"
            >前往创作台</RouterLink
          >
        </div>
        <div
          v-else
          class="history-table-scroll"
          role="region"
          aria-label="生成记录表格"
          tabindex="0"
        >
          <ElTable :data="rows" row-key="id" class="history-task-table">
            <!-- @vue-generic {Job} -->
            <ElTableColumn label="任务" min-width="330">
              <template #default="{ row: item }: { row: Job }">
                <div class="history-task">
                  <ElButton
                    link
                    v-if="item.images.length"
                    class="studio-action history-thumb"
                    :aria-label="`预览：${summary(item)}`"
                    title="预览图片"
                    @click="view(item, item.images[0])"
                  >
                    <img :src="item.images[0].url" alt="" loading="lazy" />
                  </ElButton>
                  <span v-else class="history-thumb" aria-hidden="true"><IconPhoto /></span>
                  <div class="history-task-copy">
                    <ElButton
                      link
                      class="studio-action history-title-button"
                      :title="item.prompt || summary(item)"
                      @click="openDetail(item, $event)"
                    >
                      {{ summary(item) }}
                    </ElButton>
                    <span class="history-task-meta" :title="item.model_name"
                      >{{ item.model_name }} ·
                      {{ item.has_reference ? '参考图生成' : '文生图' }}</span
                    >
                    <StudioTime class="history-mobile-date" :value="item.created_at" />
                  </div>
                </div>
              </template>
            </ElTableColumn>
            <!-- @vue-generic {Job} -->
            <ElTableColumn label="状态" width="100">
              <template #default="{ row: item }: { row: Job }">
                <ElButton
                  link
                  v-if="item.status === 'failed' || item.status === 'uncertain'"
                  class="studio-action history-status-button"
                  aria-haspopup="dialog"
                  @click="failureJob = item"
                >
                  <JobStatus :status="item.status" />
                </ElButton>
                <JobStatus v-else :status="item.status" />
              </template>
            </ElTableColumn>
            <!-- @vue-generic {Job} -->
            <ElTableColumn label="结果" min-width="150">
              <template #default="{ row: item }: { row: Job }">
                <span v-if="item.images.length">{{ item.images.length }} 张图片</span>
                <span
                  v-else-if="item.status === 'failed' || item.status === 'uncertain'"
                  class="history-row-error"
                  :title="item.error || undefined"
                >
                  {{ item.error || '未生成图片' }}
                </span>
                <span v-else class="history-task-meta">{{
                  item.status === 'queued' || item.status === 'running' ? '等待结果' : '无图片'
                }}</span>
              </template>
            </ElTableColumn>
            <!-- @vue-generic {Job} -->
            <ElTableColumn label="创建时间" min-width="200">
              <template #default="{ row: item }: { row: Job }">
                <StudioTime :value="item.created_at" />
              </template>
            </ElTableColumn>
            <!-- @vue-generic {Job} -->
            <ElTableColumn label="操作" min-width="215">
              <template #default="{ row: item }: { row: Job }">
                <div class="history-row-actions" :data-history-actions="item.id">
                  <ElButton size="small" aria-haspopup="dialog" @click="openDetail(item, $event)">
                    详情
                  </ElButton>
                  <ElButton
                    link
                    v-if="item.images.length"
                    class="studio-action history-quick-action"
                    :disabled="editBusy"
                    aria-label="编辑图片"
                    title="编辑图片"
                    @click="editImage(item.images[0])"
                  >
                    <IconEdit aria-hidden="true" />
                  </ElButton>
                  <a
                    v-if="item.images.length === 1"
                    class="history-quick-action"
                    :href="item.images[0].download_url"
                    download
                    aria-label="下载原图"
                    title="下载原图"
                    ><IconDownload aria-hidden="true"
                  /></a>
                  <ElButton
                    link
                    v-if="item.images.length !== 1"
                    class="studio-action history-quick-action"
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
                    <IconRefresh
                      v-if="item.status === 'failed' || item.status === 'uncertain'"
                      aria-hidden="true"
                    />
                    <IconCopy v-else aria-hidden="true" />
                  </ElButton>
                  <ElButton
                    link
                    v-if="!item.images.length"
                    class="studio-action history-quick-action history-danger-action"
                    :disabled="deleting || item.status === 'running'"
                    aria-label="删除生成记录"
                    title="删除生成记录"
                    @click="confirmDelete(item)"
                  >
                    <IconTrash aria-hidden="true" />
                  </ElButton>
                  <ElDropdown
                    v-if="item.images.length"
                    trigger="click"
                    @command="(command: string) => rowCommand(item, command)"
                  >
                    <ElButton
                      link
                      class="history-more-trigger"
                      :aria-label="`任务 ${item.id.slice(0, 8)} 的更多操作`"
                      >更多<IconChevronDown :size="14" aria-hidden="true"
                    /></ElButton>
                    <template #dropdown>
                      <ElDropdownMenu>
                        <ElDropdownItem v-if="item.images.length === 1" command="reuse">{{
                          item.status === 'failed' || item.status === 'uncertain'
                            ? '重新创作'
                            : '复用提示词'
                        }}</ElDropdownItem>
                        <ElDropdownItem
                          command="delete"
                          :divided="item.images.length === 1"
                          :disabled="deleting || item.status === 'running'"
                          class="history-danger-action"
                          >删除生成记录</ElDropdownItem
                        >
                      </ElDropdownMenu>
                    </template>
                  </ElDropdown>
                </div>
              </template>
            </ElTableColumn>
          </ElTable>
        </div>
      </div>

      <nav v-if="pagination && totalTasks > 0" class="history-pagination" aria-label="生成记录分页">
        <span aria-live="polite">第 {{ pagination.page }} / {{ pageCount }} 页</span>
        <ElPagination
          :current-page="pagination.page"
          :page-size="pagination.page_size"
          :total="totalTasks"
          :disabled="loading || !!error"
          layout="prev, pager, next"
          :pager-count="5"
          background
          @current-change="loadPage"
        />
      </nav>
    </template>

    <HistoryJobDrawer
      v-if="detailJob"
      :job="detailJob"
      :edit-busy="editBusy"
      :deleting="deleting"
      @close="detailJobId = null"
      @view="(image) => detailJob && view(detailJob, image, true)"
      @edit="editImage($event)"
      @reuse="reuse"
      @remove="confirmDelete"
    />
    <LibraryDialog v-if="failureJob" title="生成失败原因" @close="failureJob = null">
      <div class="history-failure-dialog">
        <p class="history-failure-task">{{ summary(failureJob) }}</p>
        <p class="history-failure-message">
          {{
            failureJob.error?.trim() ||
            '服务未提供具体失败原因，请重新生成；若仍失败，请联系管理员检查渠道。'
          }}
        </p>
      </div>
    </LibraryDialog>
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
      @close="cancelDelete"
      @confirm="remove"
    />
    <ImageViewer
      :url="preview?.url || null"
      :label="previewTitle"
      :show-title="previewShowTitle"
      :open-in-new-tab="previewOpenInNewTab"
      :download="previewActions ? preview?.download_url : undefined"
      :editable="previewActions && !!preview"
      :edit-busy="editBusy"
      @edit="previewActions && preview && editImage(preview)"
      @close="preview = null"
    />
  </section>
</template>
<style scoped>
.history-search-field {
  min-width: 180px;
  flex: 1 1 300px;
}
</style>
