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
} from '@tabler/icons-vue'
import { statusLabels } from '../api'
import type { JobStatus } from '../api'
import AccountMenu from '../components/AccountMenu.vue'
import BrandLogo from '../components/BrandLogo.vue'
import AdminEditor from '../components/AdminEditor.vue'
import AdminDashboard from '../components/AdminDashboard.vue'
import AdminJobDetail from '../components/AdminJobDetail.vue'
import StudioSelect from '../components/StudioSelect.vue'
import DateRangePicker from '../components/DateRangePicker.vue'
import { useAdminConsole } from '../features/admin/useAdminConsole'
import ChannelsSection from '../features/admin/components/ChannelsSection.vue'
import TemplatesSection from '../features/admin/components/TemplatesSection.vue'
import AdminLibrarySection from '../features/admin/components/AdminLibrarySection.vue'
import DeleteConfirmation from '../features/library/components/DeleteConfirmation.vue'
import '../admin.css'
import { fieldRule, integerError } from '../shared/form'
import type { StudioFormHandle } from '../shared/form'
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
  policyChanged,
  link,
  manageError,
  load,
  applyFilters,
  clearFilters,
  savePolicy,
  toggleChannel,
  saved,
} = useAdminConsole()
const channelEditorTitle = computed(() => {
  const selection = editor.value
  if (!canManage.value || selection?.section !== 'channels' || selection.removing) return ''
  return selection.item ? '编辑渠道' : '新增渠道'
})
const policyForm = ref<StudioFormHandle>()
const policyRules = {
  daily_user_limit: fieldRule((value) => integerError(value, '每人每日额度', 0, 2147483647)),
  daily_site_limit: fieldRule((value) => integerError(value, '全站每日额度', 0, 2147483647)),
}
async function submitPolicy() {
  if (saveBusy.value || !policyChanged.value || !(await policyForm.value?.validate())) return
  await savePolicy()
}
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
</script>

<template>
  <div class="admin-console">
    <aside class="admin-rail">
      <RouterLink :to="link('dashboard')" class="admin-brand" aria-label="依墨管理台首页">
        <BrandLogo /><span class="admin-brand-caption">管理台</span>
      </RouterLink>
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
            ><component :is="item.icon" />{{ item.name }}</a
          ></RouterLink
        >
      </nav>
      <div class="admin-rail-note"><span class="admin-live-dot"></span> 依墨图像工作室</div>
      <RouterLink :to="{ name: 'workspace' }" class="admin-rail-return"
        ><IconArrowLeft /> 返回创作台</RouterLink
      >
    </aside>
    <div class="admin-main">
      <header class="admin-topbar">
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

          <section
            v-else-if="section.id === 'policy' && policy"
            class="admin-panel admin-panel-inset admin-policy"
          >
            <header class="admin-panel-header">
              <h2>每日生成上限</h2>
              <span class="admin-context-label">北京时间每日重置</span>
            </header>
            <p class="admin-policy-summary">
              额度按成功生成的图片张数结算，预占额度会在任务结束后自动释放或结算。
            </p>
            <StudioForm
              ref="policyForm"
              :model="policyDraft"
              :rules="policyRules"
              :disabled="saveBusy"
              @submit="submitPolicy"
            >
              <div class="admin-form-fields">
                <ElFormItem label="每人每天" prop="daily_user_limit">
                  <div class="admin-unit-field">
                    <ElInput
                      v-model.number="policyDraft.daily_user_limit"
                      type="number"
                      min="0"
                      max="2147483647"
                      step="1"
                      required
                    /><span>张 / 人</span>
                  </div></ElFormItem
                ><ElFormItem label="全站普通用户" prop="daily_site_limit">
                  <div class="admin-unit-field">
                    <ElInput
                      v-model.number="policyDraft.daily_site_limit"
                      type="number"
                      min="0"
                      max="2147483647"
                      step="1"
                      required
                    /><span>张 / 日</span>
                  </div></ElFormItem
                >
              </div>
              <div class="admin-policy-actions">
                <p>管理员不受额度限制，普通用户按成功生成张数结算。</p>
                <ElButton
                  type="primary"
                  :disabled="!policyChanged"
                  :loading="saveBusy"
                  native-type="submit"
                >
                  {{ saveBusy ? '正在保存…' : '保存配额' }}
                </ElButton>
              </div>
            </StudioForm>
          </section>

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
                        <img v-if="job.images[0]" :src="job.images[0].url" alt="" /><span
                          v-else
                          class="admin-job-placeholder"
                          ><IconPhoto
                        /></span>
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
                        type="primary"
                        class="admin-task-detail-button"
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
  </div>
</template>
