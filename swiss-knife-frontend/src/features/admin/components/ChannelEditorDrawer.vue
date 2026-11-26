<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import {
  IconAdjustments,
  IconDownload,
  IconLoader2,
  IconPlus,
  IconSearch,
  IconServer2,
  IconTrash,
  IconX,
} from '@tabler/icons-vue'
import { useErrorToast } from '../../../shared/useErrorToast'
import StudioCheck from '../../../components/StudioCheck.vue'
import DeleteConfirmation from '../../library/components/DeleteConfirmation.vue'
import type { AdminChannel } from '../types'
import { useChannelEditor } from '../useChannelEditor'
import ChannelFields from './ChannelFields.vue'
import ChannelModelSettingsDialog from './ChannelModelSettingsDialog.vue'
import '../../../styles/admin/channels.css'

const props = defineProps<{ item: AdminChannel | null }>()
const emit = defineEmits<{ close: []; saved: [message: string]; modelsDeleted: [] }>()
const dialog = ref<HTMLDialogElement>()
const searchInput = ref<HTMLInputElement>()
const section = ref<'connection' | 'models'>('connection')
const {
  draft,
  loading,
  discovering,
  saving,
  deleting,
  selectedDelete,
  deleteError,
  error,
  directoryError,
  configuredError,
  protocols,
  protocolsLoading,
  limits,
  tab,
  query,
  manualId,
  manualError,
  advancedModel,
  selectedCount,
  shown,
  available,
  allShown,
  loadConfigured,
  loadProtocols,
  discover,
  setEnabled,
  setDefault,
  addManual,
  applyModel,
  confirmDelete,
  removeModel,
  save,
} = useChannelEditor(
  props.item,
  () => emit('saved', '已保存渠道。'),
  () => emit('modelsDeleted'),
)
let opener: HTMLElement | null = null

function close() {
  if (!saving.value) emit('close')
}
function selectModelTab(value: 'configured' | 'remote') {
  tab.value = value
  query.value = ''
}
function handleTabKeys(event: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  const group = event.currentTarget as HTMLElement
  const tabs = [...group.querySelectorAll<HTMLButtonElement>('button[role="tab"]:not(:disabled)')]
  const index = tabs.indexOf(event.target as HTMLButtonElement)
  if (index < 0) return
  event.preventDefault()
  const next =
    event.key === 'Home'
      ? 0
      : event.key === 'End'
        ? tabs.length - 1
        : (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length
  tabs[next].click()
  tabs[next].focus()
}
function pullModels() {
  selectModelTab('remote')
  void discover()
}
async function deleteModel() {
  await removeModel()
  if (!selectedDelete.value) {
    await nextTick()
    searchInput.value?.focus()
  }
}
async function submit(event: SubmitEvent) {
  const form = event.currentTarget as HTMLFormElement
  if (!form.checkValidity()) {
    section.value = 'connection'
    await nextTick()
    const invalid = form.querySelector('input:invalid')
    const details = invalid?.closest('details')
    if (details) details.open = true
    form.reportValidity()
    return
  }
  await save()
  if (advancedModel.value) section.value = 'models'
}
onMounted(() => {
  opener = document.activeElement as HTMLElement | null
  dialog.value?.showModal()
  void loadConfigured()
  void loadProtocols()
})
onUnmounted(() => {
  dialog.value?.close()
  if (opener?.isConnected) opener.focus()
})

useErrorToast(error)
</script>

<template>
  <dialog
    ref="dialog"
    class="admin-dialog channel-editor-drawer"
    aria-labelledby="channel-editor-title"
    @cancel.prevent="close"
  >
    <form novalidate class="admin-dialog-layout" @submit.prevent="submit">
      <header class="admin-dialog-header">
        <div class="admin-dialog-title">
          <span class="admin-symbol"><IconServer2 /></span>
          <h2 id="channel-editor-title">{{ item ? '编辑渠道' : '新增渠道' }}</h2>
        </div>
        <button
          type="button"
          class="admin-icon-button"
          aria-label="关闭渠道编辑"
          :disabled="saving"
          @click="close"
        >
          <IconX />
        </button>
      </header>

      <div
        class="channel-editor-tabs"
        role="tablist"
        aria-label="渠道设置"
        @keydown="handleTabKeys"
      >
        <button
          id="channel-connection-tab"
          type="button"
          role="tab"
          :aria-selected="section === 'connection'"
          :tabindex="section === 'connection' ? 0 : -1"
          aria-controls="channel-connection-panel"
          :disabled="saving"
          @click="section = 'connection'"
        >
          连接设置
        </button>
        <button
          id="channel-model-tab"
          type="button"
          role="tab"
          :aria-selected="section === 'models'"
          :tabindex="section === 'models' ? 0 : -1"
          aria-controls="channel-model-panel"
          :disabled="saving"
          @click="section = 'models'"
        >
          模型配置 <span v-if="selectedCount" class="channel-model-count">{{ selectedCount }}</span>
        </button>
      </div>

      <div
        v-show="section === 'connection'"
        id="channel-connection-panel"
        class="admin-dialog-body"
        role="tabpanel"
        aria-labelledby="channel-connection-tab"
      >
        <fieldset class="admin-form-fields" :disabled="saving">
          <ChannelFields v-model="draft" :item="item" :busy="saving" :protocols="protocols" />
        </fieldset>
      </div>

      <div
        v-show="section === 'models'"
        id="channel-model-panel"
        class="admin-dialog-body"
        role="tabpanel"
        aria-labelledby="channel-model-tab"
      >
        <div v-if="!limits && !protocolsLoading" class="channel-model-retry">
          <p class="channel-model-error" role="status">暂时无法读取当前协议的能力限制。</p>
          <button type="button" class="admin-button" :disabled="saving" @click="loadProtocols">
            重试
          </button>
        </div>
        <div v-if="configuredError" class="channel-model-retry">
          <p class="channel-model-error" role="alert">{{ configuredError }}</p>
          <button type="button" class="admin-button" @click="loadConfigured">重新读取模型</button>
        </div>
        <template v-else>
          <div class="admin-catalog-toolbar channel-model-search">
            <label class="admin-search">
              <IconSearch /><input
                ref="searchInput"
                v-model="query"
                placeholder="搜索名称或模型 ID"
                aria-label="搜索模型"
              />
            </label>
            <button
              type="button"
              class="admin-button"
              :disabled="loading || saving"
              @click="pullModels"
            >
              <IconDownload />{{ discovering ? '拉取中…' : '拉取上游模型' }}
            </button>
          </div>
          <p
            v-if="directoryError"
            class="channel-model-error channel-model-directory-error"
            role="alert"
          >
            {{ directoryError }}
          </p>
          <div
            class="channel-model-tabs"
            role="tablist"
            aria-label="模型来源"
            @keydown="handleTabKeys"
          >
            <button
              id="channel-configured-models"
              type="button"
              role="tab"
              :aria-selected="tab === 'configured'"
              :tabindex="tab === 'configured' ? 0 : -1"
              aria-controls="channel-model-results"
              @click="selectModelTab('configured')"
            >
              已添加
            </button>
            <button
              id="channel-upstream-models"
              type="button"
              role="tab"
              :aria-selected="tab === 'remote'"
              :tabindex="tab === 'remote' ? 0 : -1"
              aria-controls="channel-model-results"
              @click="selectModelTab('remote')"
            >
              上游目录
            </button>
          </div>
          <div
            id="channel-model-results"
            role="tabpanel"
            :aria-labelledby="
              tab === 'configured' ? 'channel-configured-models' : 'channel-upstream-models'
            "
            :aria-busy="loading"
          >
            <div v-if="loading" class="admin-loading" role="status">
              <IconLoader2 class="admin-spin" />{{
                discovering ? '正在拉取上游目录' : '正在读取已添加模型'
              }}
            </div>
            <template v-else-if="shown.length">
              <div class="admin-catalog-summary">
                <StudioCheck v-model="allShown" :disabled="saving || !available.length"
                  >启用当前结果</StudioCheck
                >
                <span>已启用 {{ selectedCount }} 个</span>
              </div>
              <div class="admin-catalog-list">
                <article v-for="row in shown" :key="row.upstream_model" class="channel-model-row">
                  <div class="channel-model-row-heading">
                    <div class="channel-model-identity">
                      <strong>{{ row.name }}</strong>
                      <span v-if="row.name !== row.upstream_model">{{ row.upstream_model }}</span>
                    </div>
                    <StudioCheck
                      :model-value="row.enabled"
                      :disabled="saving || (row.missing && !row.enabled)"
                      @update:model-value="setEnabled(row, $event)"
                      >启用<span class="sr-only">{{ row.name }}</span></StudioCheck
                    >
                  </div>
                  <div class="channel-model-row-footer">
                    <div class="channel-model-badges">
                      <span
                        class="admin-badge"
                        :data-state="row.supports_reference ? 'succeeded' : 'neutral'"
                      >
                        {{ row.supports_reference ? '支持参考图' : '未开启参考图' }}
                      </span>
                      <span v-if="row.missing" class="admin-badge" data-state="failed"
                        >目录已移除</span
                      >
                    </div>
                    <div class="channel-model-actions">
                      <button
                        type="button"
                        class="admin-catalog-default"
                        :aria-pressed="row.is_default"
                        :aria-label="`${row.is_default ? '取消默认模型' : '设为默认模型'} ${row.upstream_model}`"
                        :disabled="saving || (row.missing && !row.is_default)"
                        @click="setDefault(row)"
                      >
                        {{ row.is_default ? '默认模型' : '设为默认' }}
                      </button>
                      <button
                        type="button"
                        class="admin-button"
                        :aria-label="`${row.name} 高级配置`"
                        :disabled="saving"
                        @click="advancedModel = row"
                      >
                        <IconAdjustments aria-hidden="true" />高级配置
                      </button>
                      <button
                        v-if="row.configured || row.manual || row.enabled"
                        type="button"
                        class="admin-icon-button admin-danger-link"
                        :aria-label="`${row.configured ? '删除模型配置' : '移除模型草稿'} ${row.upstream_model}`"
                        :title="row.configured ? '删除模型配置' : '移除模型草稿'"
                        :disabled="saving"
                        @click="confirmDelete(row)"
                      >
                        <IconTrash aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                </article>
              </div>
            </template>
            <div v-else class="channel-model-empty">
              {{
                query
                  ? '没有匹配的模型。'
                  : tab === 'configured'
                    ? '还没有添加模型。可以拉取上游目录或手动添加。'
                    : '点击「拉取上游模型」获取目录。'
              }}
            </div>
          </div>

          <div class="channel-manual-entry">
            <label class="admin-search">
              <input
                v-model="manualId"
                aria-label="手动模型 ID"
                placeholder="输入模型 ID"
                maxlength="150"
                :disabled="loading || saving"
                @input="manualError = ''"
                @keydown.enter.prevent="manualId.trim() && addManual()"
              />
            </label>
            <button
              type="button"
              class="admin-button"
              :disabled="loading || saving || !manualId.trim()"
              @click="addManual"
            >
              <IconPlus />手动添加
            </button>
          </div>
          <p v-if="manualError" class="channel-model-error" role="alert">{{ manualError }}</p>
        </template>
      </div>

      <footer class="admin-dialog-footer">
        <button type="button" class="admin-button" :disabled="saving" @click="close">取消</button>
        <button
          type="submit"
          class="admin-button admin-button-primary"
          :disabled="saving || loading"
        >
          {{ saving && !deleting ? '保存中…' : '保存渠道' }}
        </button>
      </footer>
    </form>
  </dialog>

  <ChannelModelSettingsDialog
    v-if="advancedModel"
    :model="advancedModel"
    :limits="limits"
    @close="advancedModel = null"
    @apply="applyModel"
  />
  <DeleteConfirmation
    v-if="selectedDelete"
    :name="selectedDelete.name"
    :description="
      selectedDelete.configured
        ? '确认后立即删除这条本地模型配置。历史任务和图片会保留。有待处理任务时需等待任务结束后再删除。'
        : '将从本次渠道配置中移除模型草稿。'
    "
    :busy="deleting"
    :error="deleteError"
    @close="!deleting && (selectedDelete = null)"
    @confirm="deleteModel"
  />
</template>
