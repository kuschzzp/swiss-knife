<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/** 后台管理页面壳层；功能导航、列表与弹窗在此组合，查询和保存行为集中在功能 composable。 */
import { computed, nextTick, ref, watch } from 'vue'
import {
  IconArrowLeft,
  IconArrowRight,
  IconHistory,
  IconLoader2,
  IconPhoto,
  IconPlus,
  IconSearch,
  IconMenu2,
  IconX,
} from '@tabler/icons-vue'
import { statusLabels } from '../api'
import type { JobImage, JobStatus } from '../api'
import AccountMenu from '../components/AccountMenu.vue'
import BrandLogo from '../components/BrandLogo.vue'
import AdminEditor from '../components/AdminEditor.vue'
import AdminDashboard from '../components/AdminDashboard.vue'
import AdminJobDetail from '../components/AdminJobDetail.vue'
import ImageViewer from '../components/ImageViewer.vue'
import StudioSelect from '../components/StudioSelect.vue'
import DateRangePicker from '../components/DateRangePicker.vue'
import { useAdminConsole } from '../features/admin/useAdminConsole'
import ChannelsSection from '../features/admin/components/ChannelsSection.vue'
import TemplatesSection from '../features/admin/components/TemplatesSection.vue'
import AdminLibrarySection from '../features/admin/components/AdminLibrarySection.vue'
import AdminUsersSection from '../features/admin/components/AdminUsersSection.vue'
import AdminQuotaSection from '../features/admin/components/AdminQuotaSection.vue'
import AdminRedemptionsSection from '../features/admin/components/AdminRedemptionsSection.vue'
import AdminSystemSection from '../features/admin/components/AdminSystemSection.vue'
import DeleteConfirmation from '../features/library/components/DeleteConfirmation.vue'
import '../admin.css'
import { useSideNavigation } from '../shared/useSideNavigation'
const {
  libraryRefresh,
  sections,
  canManage,
  section,
  overview,
  channels,
  models,
  templates,
  policy,
  jobs,
  editor,
  detailId,
  status,
  searchDraft,
  search,
  dateFrom,
  dateTo,
  activeFrom,
  activeTo,
  channelFilter,
  page,
  loading,
  error,
  deleting,
  deleteError,
  confirmRemoval,
  saveBusy,
  statusOptions,
  channelOptions,
  link,
  manageError,
  load,
  applyFilters,
  clearFilters,
  toggleChannel,
  saved,
} = useAdminConsole()
const channelEditorTitle = computed(() => {
  const selection = editor.value
  if (!canManage.value || selection?.section !== 'channels' || selection.removing) return ''
  return selection.item ? '编辑渠道' : '新增渠道'
})
/** 删除后的焦点返回工具栏，避免原行销毁后焦点丢失。 */
const headerActions = ref<HTMLElement>()
let deleteTrigger: HTMLElement | null = null
watch(editor, (current, previous) => {
  if (current?.removing) deleteTrigger = document.activeElement as HTMLElement | null
  // 删除成功后原按钮已经销毁；取消则由确认框恢复原按钮焦点，不额外移动焦点。
  if (!current && previous?.removing)
    void nextTick(() => {
      if (!deleteTrigger?.isConnected) headerActions.value?.focus()
    })
})
/** 筛选控件只转换输入并重置分页；数据加载仍由管理用例监听。 */
function changeStatus(value: string | number) {
  status.value = value as JobStatus | ''
  page.value = 1
}
function changeChannel(value: string | number) {
  channelFilter.value = value === '' ? '' : Number(value)
  page.value = 1
}

useErrorToast(error)
const {
  open: mobileMenuOpen,
  collapsed: railCollapsed,
  narrowScreen,
  toggleNavigation,
  focusMobileNavigation,
  trapNavigation,
} = useSideNavigation('admin-navigation', 900)
const jobPreview = ref<{ images: JobImage[]; url: string } | null>(null)
watch(
  () => section.value.id,
  () => {
    mobileMenuOpen.value = false
  },
)
</script>

<template>
  <div class="admin-console" :class="{ 'admin-nav-collapsed': railCollapsed && !narrowScreen }">
    <button
      v-if="mobileMenuOpen"
      type="button"
      class="admin-nav-scrim"
      aria-label="关闭管理导航"
      tabindex="-1"
      @click="mobileMenuOpen = false"
    ></button>
    <aside
      id="admin-navigation"
      class="admin-rail"
      :class="{ 'admin-menu-open': mobileMenuOpen }"
      :role="mobileMenuOpen ? 'dialog' : undefined"
      :aria-modal="mobileMenuOpen ? true : undefined"
      aria-label="管理导航"
      :inert="narrowScreen && !mobileMenuOpen"
      @keydown.esc.prevent.stop="mobileMenuOpen = false"
      @keydown="trapNavigation"
      @transitionend.self="focusMobileNavigation"
    >
      <div class="admin-rail-heading">
        <RouterLink :to="link('dashboard')" class="admin-brand" aria-label="依墨管理台首页">
          <BrandLogo :compact="railCollapsed && !narrowScreen" /><span class="admin-brand-caption"
            >管理台</span
          >
        </RouterLink>
        <ElButton
          ref="navClose"
          text
          class="admin-nav-close"
          aria-label="关闭管理导航"
          @click="mobileMenuOpen = false"
          ><IconX
        /></ElButton>
      </div>
      <nav class="admin-nav" aria-label="管理功能">
        <span class="admin-nav-label">工作空间</span>
        <RouterLink
          v-for="item in sections"
          :key="item.id"
          v-slot="{ href, navigate }"
          :to="link(item.id)"
          custom
          ><a
            :href="href"
            :aria-label="item.name"
            :title="railCollapsed && !narrowScreen ? item.name : undefined"
            :aria-current="section.id === item.id ? 'page' : undefined"
            @click="navigate"
            ><component :is="item.icon" /><span class="admin-nav-copy">{{ item.name }}</span></a
          ></RouterLink
        >
      </nav>
      <div class="admin-rail-note"><span class="admin-live-dot"></span> 依墨图像工作室</div>
      <RouterLink
        :to="{ name: 'workspace' }"
        class="admin-rail-return"
        aria-label="返回创作台"
        :title="railCollapsed ? '返回创作台' : undefined"
        ><IconArrowLeft /><span class="admin-nav-copy">返回创作台</span></RouterLink
      >
    </aside>
    <div class="admin-main" :inert="mobileMenuOpen">
      <header class="admin-topbar">
        <ElButton
          id="admin-menu-toggle"
          ref="navToggle"
          text
          class="admin-nav-toggle"
          :aria-label="
            narrowScreen ? '打开管理导航' : railCollapsed ? '展开管理导航' : '收起管理导航'
          "
          :aria-expanded="narrowScreen ? mobileMenuOpen : !railCollapsed"
          aria-controls="admin-navigation"
          @click="toggleNavigation"
          ><IconMenu2
        /></ElButton>
        <nav class="admin-location" aria-label="当前位置">
          <ol>
            <li v-if="channelEditorTitle">{{ section.name }}</li>
            <li v-if="channelEditorTitle" aria-hidden="true">/</li>
            <li aria-current="page">{{ channelEditorTitle || section.name }}</li>
          </ol>
        </nav>
        <RouterLink :to="{ name: 'workspace' }" class="admin-mobile-return"
          >创作台 <IconArrowRight
        /></RouterLink>
        <AccountMenu admin />
      </header>
      <main class="admin-content">
        <div
          v-if="canManage && !(editor?.section === 'channels' && !editor.removing)"
          :key="section.id"
          class="admin-section"
        >
          <h1 class="sr-only">{{ section.name }}</h1>
          <div
            v-if="section.id === 'channels' || section.id === 'templates'"
            class="admin-page-header"
          >
            <div ref="headerActions" class="admin-header-actions" tabindex="-1">
              <ElButton
                type="primary"
                :disabled="loading"
                @click="
                  editor =
                    section.id === 'channels'
                      ? { section: 'channels', item: null }
                      : { section: 'templates', item: null }
                "
              >
                <IconPlus />{{ section.id === 'channels' ? '新增渠道' : '新增模板' }}
              </ElButton>
            </div>
          </div>

          <ElAlert v-if="error" type="error" :closable="false" show-icon class="admin-load-error"
            ><template #title>{{ error }}</template
            ><ElButton size="small" @click="load()">重新加载</ElButton></ElAlert
          >

          <div
            v-if="loading && section.id !== 'jobs'"
            class="admin-page-skeleton"
            role="status"
            aria-label="正在读取管理数据"
          >
            <div v-for="n in 4" :key="n"></div>
          </div>
          <AdminDashboard
            v-else-if="section.id === 'dashboard' && overview && policy"
            :overview="overview"
            :policy="policy"
          />

          <AdminLibrarySection
            v-else-if="section.id === 'library'"
            :refresh-token="libraryRefresh"
            @failed="manageError"
          />

          <ChannelsSection
            v-else-if="section.id === 'channels' && !error"
            :channels="channels"
            :models="models"
            :save-busy="saveBusy"
            @edit="(item, removing) => (editor = { section: 'channels', item, removing })"
            @toggle="toggleChannel"
          />

          <TemplatesSection
            v-else-if="section.id === 'templates' && !error"
            :templates="templates"
            @edit="(item, removing) => (editor = { section: 'templates', item, removing })"
          />

          <AdminUsersSection v-else-if="section.id === 'users'" />
          <AdminQuotaSection v-else-if="section.id === 'policy'" />
          <AdminRedemptionsSection v-else-if="section.id === 'redemptions'" />
          <AdminSystemSection v-else-if="section.id === 'system'" />

          <section v-else-if="section.id === 'jobs'" class="admin-panel admin-jobs-panel">
            <StudioForm class="admin-job-filters" @submit="applyFilters">
              <ElInput
                class="admin-job-search"
                :prefix-icon="IconSearch"
                clearable
                v-model="searchDraft"
                aria-label="搜索任务"
                placeholder="搜索账号、模型、提示词或任务 ID"
              />
              <StudioSelect
                id="admin-job-status"
                label="任务状态"
                placeholder="全部状态"
                :model-value="status"
                :options="statusOptions"
                @update:model-value="changeStatus"
              /><StudioSelect
                label="执行渠道"
                placeholder="全部渠道"
                :model-value="channelFilter"
                :options="channelOptions"
                @update:model-value="changeChannel"
              />
              <DateRangePicker v-model:start="dateFrom" v-model:end="dateTo" />
              <div class="admin-job-filter-actions">
                <ElButton type="primary" native-type="submit">筛选</ElButton>
                <ElButton text @click="clearFilters">重置</ElButton>
              </div>
            </StudioForm>
            <div class="admin-jobs-summary">
              <span>{{ jobs ? `共 ${jobs.total} 条任务` : '正在读取任务' }}</span><span
                >时间按北京时间显示</span
              >
            </div>
            <div v-if="loading" class="admin-loading" role="status">
              <IconLoader2 class="admin-spin" /> 正在读取任务
            </div>
            <template v-else-if="jobs && !error"
              ><div v-if="!jobs.items.length" class="admin-empty">
                <span class="admin-symbol"><IconHistory /></span>
                <h2>暂无匹配任务</h2>
                <ElButton
                  v-if="status || search || activeFrom || activeTo || channelFilter !== ''"
                  @click="clearFilters"
                >
                  清除筛选
                </ElButton>
              </div>
              <div
                v-else
                class="admin-table-scroll"
                tabindex="0"
                role="region"
                aria-label="生成任务表"
              >
                <ElTable :data="jobs.items" row-key="id" class="admin-task-table">
                  <ElTableColumn label="生成任务" min-width="290">
                    <template #default="{ row: job }">
                      <div class="admin-job-identity">
                        <ElButton
                          v-if="job.images[0]"
                          link
                          class="studio-action admin-job-thumbnail"
                          aria-haspopup="dialog"
                          :aria-label="`放大查看任务 ${job.id.slice(0, 8)} 的结果图`"
                          title="放大查看结果图"
                          @click.stop="jobPreview = { images: job.images, url: job.images[0].url }"
                        >
                          <img :src="job.images[0].url" alt="" />
                        </ElButton>
                        <span v-else class="admin-job-placeholder"><IconPhoto /></span>
                        <div>
                          <span class="admin-job-title"
                            ><strong>{{ job.model_name }}</strong
                            ><code
                              >{{ job.id.slice(0, 8) }} ·
                              {{ job.has_reference ? '参考图' : '文生图' }}</code
                            ></span
                          ><span class="admin-job-prompt" :title="job.prompt">{{
                            job.prompt
                          }}</span>
                          <span
                            v-if="job.status === 'failed' || job.status === 'uncertain'"
                            class="admin-job-error"
                            :title="job.error || '生成失败，原因未记录。'"
                            >{{ job.error || '生成失败，原因未记录。' }}</span
                          >
                        </div>
                      </div>
                    </template>
                  </ElTableColumn>
                  <ElTableColumn label="账号 / 渠道" min-width="160">
                    <template #default="{ row: job }">
                      <strong>{{ job.username }}</strong><small :title="job.channel_name || ''">{{
                        (job.channel_name || '历史渠道').replace(/^https?:\/\//, '')
                      }}</small>
                    </template>
                  </ElTableColumn>
                  <ElTableColumn label="状态" width="100">
                    <template #default="{ row: job }">
                      <ElTag
                        :type="
                          job.status === 'succeeded'
                            ? 'success'
                            : job.status === 'failed' || job.status === 'uncertain'
                              ? 'danger'
                              : 'info'
                        "
                        >{{ statusLabels[job.status as JobStatus] }}</ElTag
                      >
                    </template>
                  </ElTableColumn>
                  <ElTableColumn label="结果 / 请求" min-width="155">
                    <template #default="{ row: job }">
                      <span class="admin-job-result"
                        ><strong>{{ job.actual_count }} / {{ job.count }} 张</strong
                        ><small
                          >{{ job.size }} ·
                          {{
                            job.duration_seconds === null
                              ? '—'
                              : `${job.duration_seconds.toFixed(1)} 秒`
                          }}</small
                        ></span
                      >
                    </template>
                  </ElTableColumn>
                  <ElTableColumn label="提交时间" min-width="200">
                    <template #default="{ row: job }">
                      <StudioTime :value="job.created_at" />
                    </template>
                  </ElTableColumn>
                  <ElTableColumn
                    label="操作"
                    width="88"
                    align="center"
                    class-name="admin-task-actions-cell"
                    fixed="right"
                  >
                    <template #default="{ row: job }">
                      <ElButton
                        link
                        class="list-action"
                        aria-haspopup="dialog"
                        :aria-label="`查看任务 ${job.id.slice(0, 8)}`"
                        @click="detailId = job.id"
                      >
                        详情
                      </ElButton>
                    </template>
                  </ElTableColumn>
                </ElTable>
              </div>
              <nav class="admin-pagination" aria-label="任务列表分页">
                <ElPagination
                  v-model:current-page="page"
                  :page-size="jobs.page_size"
                  :total="jobs.total"
                  layout="total, prev, pager, next"
                  :pager-count="5"
                  background
                /></nav
            ></template>
          </section>
        </div>
        <AdminEditor
          v-if="editor && !editor.removing && canManage"
          :selection="editor"
          @close="editor = null"
          @saved="saved"
          @failed="manageError"
        />
      </main>
    </div>
    <DeleteConfirmation
      v-if="editor?.removing && editor.item && canManage"
      :name="editor.item.name"
      :description="
        editor.section === 'channels'
          ? '将永久删除此渠道、加密密钥和全部本地模型配置，历史生成记录及图片保留。有待处理任务时需等待任务结束后再删除。此操作无法撤销。'
          : '将永久删除此模板及示例图片，用户已有的生成记录和图片保留。此操作无法撤销。'
      "
      :busy="deleting"
      :error="deleteError"
      @close="!deleting && (editor = null)"
      @confirm="confirmRemoval"
    />
    <AdminJobDetail v-if="detailId && canManage" :id="detailId" @close="detailId = null" />
    <ImageViewer
      v-if="canManage"
      :url="jobPreview?.url ?? null"
      :urls="jobPreview?.images.map((image) => image.url)"
      :download="jobPreview?.images.find((image) => image.url === jobPreview?.url)?.download_url"
      label="任务生成结果"
      open-in-new-tab
      @switch="jobPreview && (jobPreview.url = $event)"
      @close="jobPreview = null"
    />
  </div>
</template>
