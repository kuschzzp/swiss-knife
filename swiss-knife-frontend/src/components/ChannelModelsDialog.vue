<script setup lang="ts">
import { useErrorToast, useInfoToast } from '../shared/useErrorToast'

/** 渠道模型目录弹窗；组件仅组织输入，发现、能力编辑与批量保存由 useChannelCatalog 协调。 */
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  IconAdjustments,
  IconCheck,
  IconDownload,
  IconLoader2,
  IconSearch,
  IconServer2,
  IconTrash,
  IconX,
} from '@tabler/icons-vue'
import { useChannelCatalog } from '../features/admin/useChannelCatalog'
import type { AdminChannel } from '../admin-api'
import StudioCheck from './StudioCheck.vue'
import DeleteConfirmation from '../features/library/components/DeleteConfirmation.vue'
import '../styles/admin/channels.css'

const props = defineProps<{ channel: AdminChannel }>()
const emit = defineEmits<{ close: []; saved: []; changed: [] }>()
const dialog = ref<HTMLDialogElement>()
const searchInput = ref<HTMLInputElement>()
const {
  rows,
  query,
  tab,
  loading,
  saving,
  deleting,
  selectedDelete,
  deleteError,
  error,
  expanded,
  sizeNotice,
  manualId,
  limits,
  editable,
  shown,
  count,
  allShown,
  discover,
  loadConfigured,
  addManual,
  setDefault,
  changeSizes,
  addCommonSizes,
  canSuggestCommonImageSizes,
  qualityChoices,
  backgroundChoices,
  toggleQuality,
  toggleBackground,
  confirmDelete,
  removeModel,
  save,
} = useChannelCatalog(
  props.channel,
  () => emit('saved'),
  () => emit('changed'),
)
// 删除的触发按钮已不在页面，关闭内层确认后将焦点返回仍存在的目录搜索框。
watch(selectedDelete, (current, previous) => {
  if (!current && previous && !rows.value.includes(previous))
    void nextTick(() => searchInput.value?.focus())
})
let opener: HTMLElement | null = null
/** 手动激活的双标签保持方向键导航，切换不改动模型草稿。 */
function changeTab(value: 'configured' | 'remote') {
  tab.value = value
  query.value = ''
}
function tabKey(event: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  changeTab(
    event.key === 'Home'
      ? 'configured'
      : event.key === 'End'
        ? 'remote'
        : tab.value === 'configured'
          ? 'remote'
          : 'configured',
  )
  void nextTick(() =>
    dialog.value?.querySelector<HTMLButtonElement>('[role="tab"][aria-selected="true"]')?.focus(),
  )
}
function close() {
  if (!saving.value) emit('close')
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  dialog.value?.showModal()
  void loadConfigured()
})
onUnmounted(() => {
  dialog.value?.close()
  if (opener?.isConnected) opener.focus()
})

useErrorToast(error)
useInfoToast(sizeNotice)
</script>

<template>
  <dialog
    ref="dialog"
    class="admin-dialog admin-catalog-dialog"
    aria-labelledby="catalog-title"
    @cancel.prevent="close"
  >
    <div class="admin-dialog-layout">
      <header class="admin-dialog-header">
        <div class="admin-dialog-title">
          <span class="admin-symbol"><IconServer2 /></span>
          <h2 id="catalog-title">{{ channel.name }} · 模型目录</h2>
        </div>
        <button
          class="admin-icon-button"
          type="button"
          aria-label="关闭模型目录"
          :disabled="saving"
          @click="close"
        >
          <IconX />
        </button>
      </header>
      <div class="admin-dialog-body">
        <p class="admin-dialog-description">
          选择创作台可用的模型，并设置默认模型、画幅与参考图能力。
        </p>
        <div class="channel-model-tabs" role="tablist" aria-label="模型来源" @keydown="tabKey">
          <button
            id="catalog-configured-tab"
            type="button"
            role="tab"
            :aria-selected="tab === 'configured'"
            :tabindex="tab === 'configured' ? 0 : -1"
            aria-controls="catalog-model-panel"
            @click="changeTab('configured')"
          >
            已配置
          </button>
          <button
            id="catalog-remote-tab"
            type="button"
            role="tab"
            :aria-selected="tab === 'remote'"
            :tabindex="tab === 'remote' ? 0 : -1"
            aria-controls="catalog-model-panel"
            @click="changeTab('remote')"
          >
            上游目录
          </button>
        </div>
        <div
          id="catalog-model-panel"
          role="tabpanel"
          :aria-labelledby="tab === 'configured' ? 'catalog-configured-tab' : 'catalog-remote-tab'"
        >
          <div class="admin-catalog-toolbar">
            <label class="admin-search"
              ><IconSearch aria-hidden="true" /><input
                v-model="query"
                ref="searchInput"
                placeholder="搜索模型 ID 或名称"
                aria-label="搜索模型目录"
                :disabled="loading"
            /></label>
            <button
              class="admin-button"
              type="button"
              :disabled="loading || saving"
              @click="discover"
            >
              <IconDownload /> 拉取模型
            </button>
          </div>
          <form novalidate class="admin-catalog-toolbar" @submit.prevent="addManual">
            <label class="admin-search"
              ><input
                v-model="manualId"
                aria-label="手动模型 ID"
                placeholder="手动输入模型 ID"
                maxlength="150"
                :disabled="saving || loading"
            /></label>
            <button
              type="submit"
              class="admin-button"
              :disabled="saving || loading || !editable || !manualId.trim()"
            >
              手动添加模型
            </button>
          </form>

          <div v-if="loading" class="admin-loading" role="status">
            <IconLoader2 class="admin-spin" /> 正在读取渠道模型
          </div>
          <template v-else-if="rows.length">
            <div class="admin-catalog-summary">
              <StudioCheck v-model="allShown" :disabled="saving">选择当前列表</StudioCheck
              ><span>已选 {{ count }} 个模型</span>
            </div>
            <div class="admin-catalog-list">
              <article
                v-for="row in shown"
                :key="row.upstream_model"
                class="admin-catalog-item"
                :class="{ selected: row.enabled }"
              >
                <div class="admin-catalog-row">
                  <StudioCheck
                    v-model="row.enabled"
                    :disabled="saving || (row.missing && !row.enabled)"
                    >启用</StudioCheck
                  >
                  <div>
                    <input
                      v-model="row.name"
                      class="channel-model-name"
                      maxlength="100"
                      :aria-label="`${row.upstream_model} 的显示名称`"
                      :disabled="saving"
                    />
                    <div class="channel-row-id">{{ row.upstream_model }}</div>
                  </div>
                  <div class="admin-catalog-tags">
                    <span v-if="row.missing" class="admin-badge" data-state="failed"
                      >目录已移除</span
                    >
                    <button
                      class="admin-catalog-default"
                      type="button"
                      :aria-pressed="row.is_default"
                      :disabled="saving || row.missing"
                      @click="setDefault(row)"
                    >
                      {{ row.is_default ? '默认模型' : '设为默认' }}
                    </button>
                    <button
                      v-if="row.configured || row.manual || row.enabled"
                      class="admin-button admin-danger-link"
                      type="button"
                      :disabled="saving"
                      :aria-label="`${row.configured ? '删除模型配置' : '移除模型草稿'} ${row.upstream_model}`"
                      @click="confirmDelete(row)"
                    >
                      <IconTrash aria-hidden="true" />{{ row.configured ? '删除配置' : '移除草稿' }}
                    </button>
                    <button
                      class="admin-icon-button"
                      type="button"
                      :aria-label="`配置模型 ${row.upstream_model}`"
                      :aria-expanded="expanded === row.upstream_model"
                      :disabled="saving"
                      @click="
                        expanded = expanded === row.upstream_model ? null : row.upstream_model
                      "
                    >
                      <IconAdjustments />
                    </button>
                  </div>
                </div>
                <div
                  v-if="expanded === row.upstream_model"
                  class="admin-catalog-settings admin-form-fields"
                >
                  <label
                    >单次最多张数<input
                      v-model.number="row.max_images"
                      type="number"
                      min="1"
                      :max="limits.max_images"
                      :disabled="saving"
                  /></label>
                  <label class="admin-field-wide"
                    >可用尺寸<input
                      :value="row.sizes.join(', ')"
                      placeholder="1024x1024, auto"
                      :disabled="saving"
                      @change="changeSizes(row, $event)"
                  /></label>
                  <div
                    v-if="canSuggestCommonImageSizes(row.upstream_model)"
                    class="admin-field-wide"
                  >
                    <button
                      class="admin-button"
                      type="button"
                      :disabled="saving || !editable || row.missing || row.sizes.length >= 20"
                      @click="addCommonSizes(row)"
                    >
                      追加常用画幅到草稿
                    </button>
                  </div>
                  <StudioCheck
                    v-model="row.supports_reference"
                    :disabled="saving || !limits.reference"
                    >支持参考图</StudioCheck
                  >
                  <fieldset class="admin-capability-group admin-field-wide">
                    <legend>可选质量</legend>
                    <div class="admin-capability-options">
                      <StudioCheck
                        v-for="option in qualityChoices"
                        :key="option.value"
                        :model-value="row.quality_options.includes(option.value)"
                        :disabled="saving || !limits.quality_options.includes(option.value)"
                        @update:model-value="toggleQuality(row, option.value, $event)"
                        >{{ option.label }}</StudioCheck
                      >
                    </div>
                  </fieldset>
                  <fieldset class="admin-capability-group admin-field-wide">
                    <legend>可选背景</legend>
                    <div class="admin-capability-options">
                      <StudioCheck
                        v-for="option in backgroundChoices"
                        :key="option.value"
                        :model-value="row.background_options.includes(option.value)"
                        :disabled="saving || !limits.background_options.includes(option.value)"
                        @update:model-value="toggleBackground(row, option.value, $event)"
                        >{{ option.label }}</StudioCheck
                      >
                    </div>
                  </fieldset>
                </div>
              </article>
            </div>
            <p v-if="!shown.length" class="admin-catalog-note">没有匹配的模型，试试其他关键词。</p>
          </template>
          <div v-else-if="!error" class="admin-empty">
            <span class="admin-symbol"><IconServer2 /></span>
            <h2>还没有模型配置</h2>
            <p>拉取上游模型目录，或使用模型 ID 手动添加。</p>
          </div>
        </div>
      </div>
      <footer class="admin-dialog-footer">
        <button class="admin-button" type="button" :disabled="saving" @click="close">取消</button
        ><button
          class="admin-button admin-button-primary"
          type="button"
          :disabled="loading || saving || !editable"
          @click="save"
        >
          <IconCheck /> {{ saving ? '正在保存…' : '保存启用模型' }}
        </button>
      </footer>
    </div>
  </dialog>
  <DeleteConfirmation
    v-if="selectedDelete"
    :name="selectedDelete.upstream_model"
    :description="
      selectedDelete.configured
        ? '将永久删除该模型的本地配置，历史生成记录和图片保留。这不会删除上游服务商的模型；之后仍可从目录重新添加。有待处理任务时需等待任务结束后再删除。'
        : '仅从当前编辑草稿移除此模型，不会删除上游服务商的模型。'
    "
    :busy="deleting"
    :error="deleteError"
    @close="!deleting && (selectedDelete = null)"
    @confirm="removeModel"
  />
</template>
