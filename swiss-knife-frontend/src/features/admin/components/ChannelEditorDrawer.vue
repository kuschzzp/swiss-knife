<script setup lang="ts">
/** 渠道编辑沿用自由切换的连接 / 模型工作区，所有模型修改先保留为会话草稿。 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  IconAdjustments,
  IconArrowRight,
  IconDownload,
  IconHelpCircle,
  IconLoader2,
  IconPlus,
  IconSearch,
  IconServer2,
  IconTrash,
} from '@tabler/icons-vue'
import { useErrorToast } from '../../../shared/useErrorToast'
import type { StudioFormHandle } from '../../../shared/form'
import { channelFormRules } from '../channelForm'
import StudioCheck from '../../../components/StudioCheck.vue'
import StudioToggle from '../../../components/StudioToggle.vue'
import DeleteConfirmation from '../../library/components/DeleteConfirmation.vue'
import type { CatalogModel, AdminChannel } from '../types'
import { useChannelEditor } from '../useChannelEditor'
import ChannelFields from './ChannelFields.vue'
import ChannelGuideDialog from './ChannelGuideDialog.vue'
import ChannelModelSettingsDialog from './ChannelModelSettingsDialog.vue'
import '../../../styles/admin/channels.css'

const props = defineProps<{ item: AdminChannel | null }>()
const emit = defineEmits<{ close: []; saved: [message: string] }>()
const form = ref<StudioFormHandle>()
const guideOpen = ref(false)
const section = ref<'connection' | 'models'>('connection')
const searchInput = ref<{ focus: () => void }>()
const {
  draft,
  rows,
  loading,
  discovering,
  saving,
  selectedDelete,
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
} = useChannelEditor(props.item, () => emit('saved', '已保存渠道。'))
const configuredCount = computed(
  () => rows.value.filter((row) => row.configured || row.manual || row.enabled).length,
)
const protocolLabel = computed(
  () =>
    protocols.value.find((entry) => entry.protocol === draft.value.protocol)?.label ??
    (draft.value.protocol === 'gemini' ? 'Gemini' : 'OpenAI'),
)
const modelTabs = computed(() => [
  { label: `已添加 ${configuredCount.value}`, value: 'configured' },
  { label: '上游目录', value: 'remote' },
])
const rules = computed(() => channelFormRules(props.item, draft.value))

function close() {
  if (!saving.value) emit('close')
}
watch(
  () => [draft.value.protocol, draft.value.base_url, draft.value.api_key],
  () => {
    // 连接变化只使目录失效，不跳转页面、不丢弃模型草稿。
    tab.value = 'configured'
    query.value = ''
    error.value = ''
  },
)
watch(
  () => [draft.value.name, draft.value.display_name, draft.value.priority],
  () => {
    error.value = ''
  },
)
async function pullModels() {
  if (
    loading.value ||
    saving.value ||
    configuredError.value ||
    !(await form.value?.validate(['base_url', 'api_key']))
  )
    return
  // 拉取目录仅依赖连接信息；渠道名称和优先级留到保存时校验。
  tab.value = 'remote'
  query.value = ''
  if (section.value === 'connection') {
    section.value = 'models'
    await nextTick()
    searchInput.value?.focus()
  }
  await discover()
}
function changeModelTab() {
  query.value = ''
}
function addManualModel() {
  if (loading.value || saving.value || configuredError.value) return
  addManual()
}
function modelSummary(row: CatalogModel) {
  const parts = [
    (row.output_formats?.length ? row.output_formats : ['png'])
      .map((item) => item.toUpperCase())
      .join(' / '),
    row.sizes.length > 3 ? `${row.sizes.length} 种尺寸` : row.sizes.join(' / '),
    `单次 ≤ ${row.max_images} 张`,
  ]
  if (row.supports_reference)
    parts.push(row.max_references ? `参考图 ≤ ${row.max_references} 张` : '参考图采用协议上限')
  if (row.supports_mask) parts.push('遮罩图')
  if (row.supports_markup) parts.push('标记图')
  return parts.join(' · ')
}
async function submit() {
  if (saving.value || loading.value || configuredError.value || !(await form.value?.validate()))
    return
  await save()
  if (advancedModel.value) section.value = 'models'
}
async function deleteModel() {
  await removeModel()
  if (!selectedDelete.value) {
    await nextTick()
    searchInput.value?.focus()
  }
}
onMounted(() => {
  void loadConfigured()
  void loadProtocols()
})
useErrorToast(error)
</script>

<template>
  <section class="channel-config-workspace" aria-labelledby="channel-editor-title">
    <StudioForm
      ref="form"
      :model="draft"
      :rules="rules"
      @invalid="section = 'connection'"
      @submit="submit"
    >
      <h1 id="channel-editor-title" class="sr-only">{{ item ? '编辑渠道' : '新增渠道' }}</h1>
      <header class="channel-editor-toolbar">
        <ElSegmented
          v-model="section"
          class="channel-editor-tabs"
          :options="[
            { label: '连接设置', value: 'connection' },
            { label: '模型配置', value: 'models' },
          ]"
          aria-label="渠道设置"
          :disabled="saving"
        />
        <div class="channel-config-header-actions">
          <ElTooltip content="参数说明" placement="bottom">
            <ElButton
              link
              class="channel-help-button"
              aria-label="参数说明"
              @click="guideOpen = true"
            >
              <IconHelpCircle aria-hidden="true" />
            </ElButton>
          </ElTooltip>
          <ElButton :disabled="saving" @click="close">取消</ElButton>
          <ElButton
            type="primary"
            native-type="submit"
            :loading="saving"
            :disabled="loading || !!configuredError"
          >
            {{ saving ? '保存中…' : '保存渠道' }}
          </ElButton>
        </div>
      </header>

      <section
        v-show="section === 'connection'"
        class="channel-config-section"
        aria-labelledby="channel-basic-heading"
      >
        <div class="channel-config-section-heading">
          <div>
            <h2 id="channel-basic-heading">连接设置</h2>
            <p>设置渠道地址、密钥和路由优先级</p>
          </div>
          <span class="channel-config-protocol">{{ protocolLabel }} 协议</span>
        </div>
        <fieldset class="admin-form-fields channel-config-fields" :disabled="saving">
          <ChannelFields v-model="draft" :item="item" :busy="saving" :protocols="protocols" />
        </fieldset>
        <p v-if="protocolsLoading" class="channel-config-note" role="status">正在读取协议能力…</p>
        <div v-else-if="!limits" class="channel-config-inline-alert" role="status">
          暂时无法读取当前协议的能力限制，模型能力需管理员确认。
          <ElButton :disabled="saving" @click="loadProtocols">重试</ElButton>
        </div>
        <div class="channel-connection-actions">
          <ElButton
            type="primary"
            :disabled="loading || saving || !!configuredError"
            :loading="discovering"
            @click="pullModels"
          >
            下一步<IconArrowRight aria-hidden="true" />
          </ElButton>
        </div>
      </section>

      <section
        v-show="section === 'models'"
        class="channel-models-section"
        aria-labelledby="channel-models-heading"
      >
        <header class="channel-models-heading">
          <div class="channel-config-section-heading">
            <div>
              <h2 id="channel-models-heading">模型配置</h2>
              <p>启停、删除、默认模型与能力调整均在保存渠道后生效</p>
            </div>
          </div>
          <span class="channel-model-total">{{ selectedCount }} 个已启用</span>
        </header>
        <div v-if="configuredError" class="channel-config-inline-alert" role="alert">
          {{ configuredError }}
          <ElButton :disabled="loading || saving" @click="loadConfigured">重新读取模型</ElButton>
        </div>
        <template v-else>
          <div class="channel-model-toolbar">
            <ElInput
              ref="searchInput"
              v-model="query"
              :prefix-icon="IconSearch"
              aria-label="搜索模型"
              placeholder="搜索名称或模型 ID"
              clearable
            />
            <ElButton :disabled="loading || saving" :loading="discovering" @click="pullModels">
              <IconDownload v-if="!discovering" aria-hidden="true" />
              {{ discovering ? '拉取中…' : '拉取上游模型' }}
            </ElButton>
          </div>
          <div v-if="directoryError" class="channel-config-inline-alert" role="alert">
            {{ directoryError }}
          </div>
          <div class="channel-model-filter-row">
            <ElSegmented
              v-model="tab"
              :options="modelTabs"
              aria-label="模型来源"
              :disabled="saving"
              @change="changeModelTab"
            />
            <StudioCheck
              v-if="shown.length"
              v-model="allShown"
              :disabled="saving || loading || !available.length"
              >启用当前结果</StudioCheck
            >
          </div>
          <div v-if="loading" class="channel-model-loading" role="status">
            <IconLoader2 class="admin-spin" aria-hidden="true" />
            {{ discovering ? '正在拉取上游目录…' : '正在读取已配置模型…' }}
          </div>
          <div v-else-if="shown.length" class="channel-model-list">
            <article
              v-for="row in shown"
              :key="row.upstream_model"
              class="channel-config-model-row"
            >
              <div class="channel-config-model-identity">
                <div class="channel-config-model-title">
                  <h3>{{ row.name }}</h3>
                  <span v-if="row.is_default" class="channel-config-default">默认模型</span>
                  <span v-if="row.missing" class="channel-config-missing">目录中已移除</span>
                  <span
                    v-else-if="!row.configured && !row.manual && !row.enabled"
                    class="channel-model-candidate"
                    >未添加</span
                  >
                </div>
                <code>{{ row.upstream_model }}</code>
                <p class="channel-config-model-summary" :title="`尺寸：${row.sizes.join(', ')}`">
                  {{ modelSummary(row) }}
                </p>
              </div>
              <div class="channel-config-model-actions">
                <ElButton
                  link
                  class="channel-model-default"
                  :aria-pressed="row.is_default"
                  :aria-label="`${row.is_default ? '取消默认模型' : '设为默认模型'} ${row.upstream_model}`"
                  :disabled="saving || (row.missing && !row.is_default)"
                  @click="setDefault(row)"
                >
                  {{ row.is_default ? '当前默认' : '设为默认' }}
                </ElButton>
                <StudioToggle
                  :model-value="row.enabled"
                  :disabled="saving || (row.missing && !row.enabled)"
                  @update:model-value="setEnabled(row, $event)"
                  >启用<span class="sr-only"> {{ row.name }}</span></StudioToggle
                >
                <ElButton
                  class="channel-model-configure"
                  :aria-label="`配置模型 ${row.upstream_model}`"
                  :disabled="saving"
                  @click="advancedModel = row"
                >
                  <IconAdjustments aria-hidden="true" />配置
                </ElButton>
                <ElButton
                  v-if="row.configured || row.manual || row.enabled"
                  text
                  class="channel-model-delete"
                  :aria-label="`${row.configured ? '删除模型配置' : '移除模型草稿'} ${row.upstream_model}`"
                  :title="row.configured ? '删除模型配置' : '移除模型草稿'"
                  :disabled="saving"
                  @click="confirmDelete(row)"
                >
                  <IconTrash aria-hidden="true" />
                </ElButton>
                <span v-else class="channel-model-delete-placeholder" aria-hidden="true" />
              </div>
            </article>
          </div>
          <div v-else class="channel-model-empty-state">
            <IconServer2 aria-hidden="true" />
            <h3>
              {{
                query ? '没有匹配的模型' : tab === 'remote' ? '上游目录暂无模型' : '还没有添加模型'
              }}
            </h3>
            <p>
              {{
                query ? '试试其他名称或模型 ID。' : '可以拉取上游目录，也可以在下方手动添加模型。'
              }}
            </p>
          </div>
          <div class="channel-manual-entry">
            <label for="channel-manual-id">手动添加模型</label>
            <div class="channel-manual-controls">
              <ElInput
                id="channel-manual-id"
                v-model="manualId"
                aria-label="手动模型 ID"
                placeholder="输入上游模型 ID"
                maxlength="150"
                :spellcheck="false"
                :disabled="loading || saving"
                @input="manualError = ''"
                @keydown.enter.prevent="addManualModel"
              />
              <ElButton :disabled="loading || saving || !manualId.trim()" @click="addManualModel">
                <IconPlus aria-hidden="true" />手动添加
              </ElButton>
            </div>
            <p v-if="manualError" class="channel-settings-error" role="alert">
              {{ manualError }}
            </p>
          </div>
        </template>
      </section>
    </StudioForm>

    <ChannelGuideDialog v-if="guideOpen" @close="guideOpen = false" />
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
          ? '将从当前草稿中移除，点击“保存渠道”后才会删除；取消编辑会放弃删除。历史任务和图片会保留，有待处理任务时无法保存删除。'
          : '将从本次渠道配置中移除模型草稿。'
      "
      :busy="saving"
      @close="!saving && (selectedDelete = null)"
      @confirm="deleteModel"
    />
  </section>
</template>
