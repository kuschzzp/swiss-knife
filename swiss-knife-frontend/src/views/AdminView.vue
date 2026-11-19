<script setup lang="ts">
/** 后台管理页面壳层；功能导航、列表与弹窗在此组合，查询和保存行为集中在功能 composable。 */
import { nextTick, ref, watch } from 'vue'
import {
  IconAperture,
  IconArrowLeft,
  IconArrowRight,
  IconChevronLeft,
  IconChevronRight,
  IconHistory,
  IconLoader2,
  IconLogout,
  IconPhoto,
  IconPlus,
  IconRefresh,
  IconSearch,
  IconUserShield,
} from '@tabler/icons-vue'
import { formatDate, statusLabels } from '../api'
import type { JobStatus } from '../api'
import AdminEditor from '../components/AdminEditor.vue'
import AdminDashboard from '../components/AdminDashboard.vue'
import AdminJobDetail from '../components/AdminJobDetail.vue'
import JobFailureReason from '../components/JobFailureReason.vue'
import ChannelModelsDialog from '../components/ChannelModelsDialog.vue'
import StudioSelect from '../components/StudioSelect.vue'
import DateRangePicker from '../components/DateRangePicker.vue'
import { useAdminConsole } from '../features/admin/useAdminConsole'
import ChannelsSection from '../features/admin/components/ChannelsSection.vue'
import TemplatesSection from '../features/admin/components/TemplatesSection.vue'
import AdminLibrarySection from '../features/admin/components/AdminLibrarySection.vue'
import DeleteConfirmation from '../features/library/components/DeleteConfirmation.vue'
import '../admin.css'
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
  policyDraft,
  editor,
  catalogChannel,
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
  logoutBusy,
  statusOptions,
  channelOptions,
  policyChanged,
  today,
  link,
  manageError,
  load,
  applyFilters,
  clearFilters,
  savePolicy,
  toggleChannel,
  leave,
  saved,
  catalogSaved,
  catalogChanged,
  session,
} = useAdminConsole()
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
</script>

<template>
  <div class="admin-console">
    <aside class="admin-rail">
      <RouterLink :to="link('dashboard')" class="admin-brand" aria-label="折光管理台首页"
        ><span class="admin-brand-mark"><IconAperture /></span
        ><span><strong>折光</strong><small>管理台</small></span></RouterLink
      >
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
            :aria-current="section.id === item.id ? 'page' : undefined"
            @click="navigate"
            ><component :is="item.icon" />{{ item.name
            }}<IconChevronRight class="admin-nav-arrow" /></a
        ></RouterLink>
      </nav>
      <div class="admin-rail-note"><span class="admin-live-dot"></span> 图片创作管理中心</div>
      <RouterLink :to="{ name: 'workspace' }" class="admin-rail-return"
        ><IconArrowLeft /> 返回创作台</RouterLink
      >
    </aside>
    <div class="admin-main">
      <header class="admin-topbar">
        <span class="admin-location"
          ><span>折光管理台</span><IconChevronRight />{{ section.name }}</span
        ><RouterLink :to="{ name: 'workspace' }" class="admin-mobile-return"
          >创作台 <IconArrowRight
        /></RouterLink>
        <div class="admin-account">
          <span class="admin-account-icon"><IconUserShield /></span
          ><span>{{ session.user?.username }}</span
          ><button class="admin-button" type="button" :disabled="logoutBusy" @click="leave">
            <IconLogout />{{ logoutBusy ? '正在退出…' : '退出登录' }}
          </button>
        </div>
      </header>
      <main class="admin-content">
        <div v-if="canManage" :key="section.id" class="admin-section">
          <div class="admin-page-header">
            <div class="admin-page-intro">
              <div class="admin-page-title">
                <h1>{{ section.name }}</h1>
                <span v-if="section.id === 'dashboard'" class="admin-page-date">{{ today }}</span>
              </div>
            </div>
            <div ref="headerActions" class="admin-header-actions" tabindex="-1">
              <button
                class="admin-button"
                type="button"
                :disabled="loading || saveBusy"
                @click="load"
              >
                <IconRefresh :class="{ 'admin-spin': loading }" />刷新</button
              ><button
                v-if="section.id === 'channels' || section.id === 'templates'"
                class="admin-button admin-button-primary"
                type="button"
                :disabled="loading"
                @click="
                  editor =
                    section.id === 'channels'
                      ? { section: 'channels', item: null }
                      : { section: 'templates', item: null }
                "
              >
                <IconPlus />{{ section.id === 'channels' ? '新增渠道' : '新增模板' }}
              </button>
            </div>
          </div>
          <p v-if="error" class="admin-feedback admin-feedback-error" role="alert">
            {{ error }}
          </p>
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
            @catalog="catalogChannel = $event"
            @toggle="toggleChannel"
          />

          <TemplatesSection
            v-else-if="section.id === 'templates' && !error"
            :templates="templates"
            @edit="(item, removing) => (editor = { section: 'templates', item, removing })"
          />

          <section
            v-else-if="section.id === 'policy' && policy"
            class="admin-panel admin-panel-inset admin-policy"
          >
            <header class="admin-panel-header">
              <h2>每日生成上限</h2>
              <span class="admin-context-label">北京时间每日重置</span>
            </header>
            <form novalidate @submit.prevent="savePolicy">
              <div class="admin-form-fields">
                <label
                  >每人每天
                  <div class="admin-unit-field">
                    <input
                      v-model.number="policyDraft.daily_user_limit"
                      type="number"
                      min="0"
                      max="2147483647"
                      step="1"
                      required
                    /><span>张 / 人</span>
                  </div></label
                ><label
                  >全站普通用户
                  <div class="admin-unit-field">
                    <input
                      v-model.number="policyDraft.daily_site_limit"
                      type="number"
                      min="0"
                      max="2147483647"
                      step="1"
                      required
                    /><span>张 / 日</span>
                  </div></label
                >
              </div>
              <div class="admin-policy-actions">
                <p>管理员不受额度限制，普通用户按成功生成张数结算。</p>
                <button
                  class="admin-button admin-button-primary"
                  :disabled="!policyChanged || saveBusy"
                  type="submit"
                >
                  {{ saveBusy ? '正在保存…' : '保存配额' }}
                </button>
              </div>
            </form>
          </section>

          <section v-else-if="section.id === 'jobs'" class="admin-panel admin-jobs-panel">
            <form class="admin-job-filters" novalidate @submit.prevent="applyFilters">
              <label class="admin-search"
                ><IconSearch /><input
                  v-model="searchDraft"
                  aria-label="搜索任务"
                  placeholder="搜索账号、模型、提示词或任务 ID" /></label
              ><StudioSelect
                id="admin-job-status"
                label="任务状态"
                :model-value="status"
                :options="statusOptions"
                @update:model-value="changeStatus"
              /><StudioSelect
                label="执行渠道"
                :model-value="channelFilter"
                :options="channelOptions"
                @update:model-value="changeChannel"
              />
              <DateRangePicker v-model:start="dateFrom" v-model:end="dateTo" />
              <button class="admin-button admin-button-primary" type="submit">筛选</button
              ><button class="admin-channel-toggle" type="button" @click="clearFilters">
                重置
              </button>
            </form>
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
                <button
                  v-if="status || search || activeFrom || activeTo || channelFilter !== ''"
                  class="admin-button"
                  type="button"
                  @click="clearFilters"
                >
                  清除筛选
                </button>
              </div>
              <div
                v-else
                class="admin-table-scroll"
                tabindex="0"
                role="region"
                aria-label="生成任务表"
              >
                <table class="admin-table admin-rich-jobs">
                  <thead>
                    <tr>
                      <th scope="col">生成任务</th>
                      <th scope="col">账号 / 渠道</th>
                      <th scope="col">状态</th>
                      <th scope="col">结果 / 请求</th>
                      <th scope="col">提交时间</th>
                      <th scope="col">耗时</th>
                      <th scope="col">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="job in jobs.items" :key="job.id">
                      <th scope="row">
                        <div class="admin-job-identity">
                          <img v-if="job.images[0]" :src="job.images[0].url" alt="" /><span
                            v-else
                            class="admin-job-placeholder"
                            ><IconPhoto
                          /></span>
                          <div>
                            <strong>{{ job.model_name }}</strong><span class="admin-job-prompt">{{
                              job.prompt
                            }}</span
                            ><code
                              >{{ job.id.slice(0, 8) }} ·
                              {{ job.has_reference ? '参考图' : '文生图' }}</code
                            >
                            <JobFailureReason
                              v-if="job.status === 'failed' || job.status === 'uncertain'"
                              :error="job.error"
                            />
                          </div>
                        </div>
                      </th>
                      <td>
                        <strong>{{ job.username }}</strong><small>{{
                          job.channel_name || '历史渠道'
                        }}</small>
                      </td>
                      <td>
                        <span class="admin-badge" :data-state="job.status">{{
                          statusLabels[job.status]
                        }}</span>
                      </td>
                      <td class="admin-nowrap">
                        {{ job.actual_count }} / {{ job.count }} 张<small>{{ job.size }}</small>
                      </td>
                      <td class="admin-nowrap">
                        {{ formatDate(job.created_at) }}
                      </td>
                      <td class="admin-nowrap">
                        {{
                          job.duration_seconds === null
                            ? '—'
                            : `${job.duration_seconds.toFixed(1)} 秒`
                        }}
                      </td>
                      <td>
                        <button
                          class="admin-button admin-task-open"
                          type="button"
                          :aria-label="`查看任务 ${job.id.slice(0, 8)}`"
                          @click="detailId = job.id"
                        >
                          详情 <IconArrowRight />
                        </button>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <nav class="admin-pagination" aria-label="任务列表分页">
                <span
                  >第 {{ page }} 页 / 共
                  {{ Math.max(1, Math.ceil(jobs.total / jobs.page_size)) }}
                  页</span
                ><button
                  class="admin-button"
                  type="button"
                  :disabled="page <= 1"
                  @click="page -= 1"
                >
                  <IconChevronLeft />上一页</button
                ><button
                  class="admin-button"
                  type="button"
                  :disabled="!jobs.next_page"
                  @click="page = jobs?.next_page ?? page"
                >
                  下一页<IconChevronRight />
                </button></nav
            ></template>
          </section>
        </div>
      </main>
    </div>
    <AdminEditor
      v-if="editor && !editor.removing && canManage"
      :selection="editor"
      @close="editor = null"
      @saved="saved"
      @failed="manageError"
    />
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
    <ChannelModelsDialog
      v-if="catalogChannel && canManage"
      :channel="catalogChannel"
      @close="catalogChannel = null"
      @saved="catalogSaved"
      @changed="catalogChanged"
    />
    <AdminJobDetail v-if="detailId && canManage" :id="detailId" @close="detailId = null" />
  </div>
</template>
