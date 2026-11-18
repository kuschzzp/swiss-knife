<script setup lang="ts">
/** 渠道模型目录弹窗；组件仅组织输入，发现、能力编辑与批量保存由 useChannelCatalog 协调。 */
import { onMounted, onUnmounted, ref } from 'vue'
import {
  IconAdjustments,
  IconCheck,
  IconDownload,
  IconLoader2,
  IconSearch,
  IconServer2,
  IconX,
} from '@tabler/icons-vue'
import { useChannelCatalog } from '../features/admin/useChannelCatalog'
import type { AdminChannel } from '../admin-api'
import StudioCheck from './StudioCheck.vue'

const props = defineProps<{ channel: AdminChannel }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const dialog = ref<HTMLDialogElement>()
const {
  rows,
  query,
  loading,
  saving,
  error,
  expanded,
  notice,
  sizeNotice,
  source,
  manualId,
  limits,
  editable,
  shown,
  count,
  allShown,
  discover,
  addManual,
  setDefault,
  changeSizes,
  addCommonSizes,
  canSuggestCommonImageSizes,
  qualityChoices,
  backgroundChoices,
  toggleQuality,
  toggleBackground,
  save,
} = useChannelCatalog(props.channel, () => emit('saved'))
let opener: HTMLElement | null = null
function close() {
  if (!saving.value) emit('close')
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  dialog.value?.showModal()
  void discover()
})
onUnmounted(() => {
  dialog.value?.close()
  if (opener?.isConnected) opener.focus()
})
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
        <div class="admin-catalog-toolbar">
          <label class="admin-search"
            ><IconSearch aria-hidden="true" /><input
              v-model="query"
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
            <IconDownload /> 重新拉取
          </button>
        </div>
        <p class="admin-catalog-note">
          {{ notice || '勾选需要提供给用户的模型；是否支持生图仍需核对。' }}
          {{ source === 'builtin' ? '参考列表' : source === 'remote' ? '远程目录' : '手动配置' }} ·
          协议单次最多 {{ limits.max_images }} 张。
        </p>
        <form class="admin-catalog-toolbar" @submit.prevent="addManual">
          <label class="admin-search"
            ><input
              v-model="manualId"
              aria-label="手动模型 ID"
              placeholder="上游模型 ID / 推理接入点"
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
        <p v-if="error" class="admin-feedback admin-feedback-error" role="alert">
          {{ error }}
        </p>
        <p v-if="sizeNotice" class="admin-catalog-note" role="status">{{ sizeNotice }}</p>
        <div v-if="loading" class="admin-loading" role="status">
          <IconLoader2 class="admin-spin" /> 正在读取渠道模型
        </div>
        <template v-else-if="rows.length">
          <div class="admin-catalog-summary">
            <StudioCheck v-model="allShown" :disabled="saving">选择当前列表</StudioCheck
            ><span>已启用 {{ count }} / {{ rows.length }} 个模型</span>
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
                  >{{ row.upstream_model }}</StudioCheck
                >
                <div class="admin-catalog-tags">
                  <span v-if="row.missing" class="admin-badge" data-state="failed">目录已移除</span>
                  <span v-else-if="row.image_candidate" class="admin-badge" data-state="queued"
                    >图像模型</span
                  >
                  <span v-else class="admin-badge">能力待确认</span>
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
                    class="admin-icon-button"
                    type="button"
                    :aria-label="`配置模型 ${row.upstream_model}`"
                    :aria-expanded="expanded === row.upstream_model"
                    :disabled="saving"
                    @click="expanded = expanded === row.upstream_model ? null : row.upstream_model"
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
                  >显示名称<input v-model="row.name" maxlength="100" :disabled="saving"
                /></label>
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
                <div v-if="canSuggestCommonImageSizes(row.upstream_model)" class="admin-field-wide">
                  <button
                    class="admin-button"
                    type="button"
                    :disabled="saving || !editable || row.missing || row.sizes.length >= 20"
                    @click="addCommonSizes(row)"
                  >
                    追加常用画幅到草稿
                  </button>
                  <p class="admin-form-hint">
                    GPT Image 2 系列尺寸建议：自动、1:1、2:3 / 3:2、3:4 / 4:3、4:5 / 5:4、9:16 /
                    16:9、21:9。保留现有尺寸，最多 20 项；仅修改草稿，不自动保存或验证上游权限。
                  </p>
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
                <p class="admin-form-hint admin-field-wide">
                  仅开启渠道已验证支持的能力。未勾选时，创作台使用自动设置。
                </p>
              </div>
            </article>
          </div>
          <p v-if="!shown.length" class="admin-catalog-note">没有匹配的模型，试试其他关键词。</p>
        </template>
        <div v-else-if="!error" class="admin-empty">渠道尚未返回模型。</div>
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
</template>
