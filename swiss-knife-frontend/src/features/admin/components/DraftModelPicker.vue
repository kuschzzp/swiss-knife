<script setup lang="ts">
import { useErrorToast } from '../../../shared/useErrorToast'

/** 渠道草稿内的模型选择器，确认时才回填，取消时完整丢弃本次勾选。 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { IconDownload, IconLoader2, IconPlus, IconSearch, IconX } from '@tabler/icons-vue'
import StudioCheck from '../../../components/StudioCheck.vue'
import type { CatalogModel } from '../types'
import { suggestedImageSizeProfile } from '../../../domain/imageSizes'
const props = defineProps<{ rows: CatalogModel[]; loading: boolean; error: string }>()
const emit = defineEmits<{ close: []; discover: []; apply: [rows: CatalogModel[]] }>()
const dialog = ref<HTMLDialogElement>()
const searchInput = ref<HTMLInputElement>()
const tab = ref<'configured' | 'remote'>('configured')
const query = ref('')
const manualId = ref('')
const manualError = ref('')
const localRows = ref<CatalogModel[]>(
  structuredClone(
    props.rows.map((row) => ({
      ...row,
      sizes: [...row.sizes],
      quality_options: [...row.quality_options],
      background_options: [...row.background_options],
    })),
  ),
)
const selection = new Set(
  localRows.value
    .filter((row) => row.configured || row.manual || row.enabled)
    .map((row) => row.upstream_model),
)
let opener: HTMLElement | null = null
watch(
  () => props.rows,
  (rows) => {
    const existing = new Set(localRows.value.map((row) => row.upstream_model))
    for (const row of rows)
      if (!existing.has(row.upstream_model))
        localRows.value.push({
          ...row,
          sizes: [...row.sizes],
          quality_options: [...row.quality_options],
          background_options: [...row.background_options],
        })
  },
)
const shown = computed(() =>
  localRows.value.filter(
    (row) =>
      (tab.value === 'remote' || selection.has(row.upstream_model) || row.enabled || row.manual) &&
      `${row.name} ${row.upstream_model}`
        .toLocaleLowerCase()
        .includes(query.value.trim().toLocaleLowerCase()),
  ),
)
const count = computed(() => localRows.value.filter((row) => row.enabled).length)
const allShown = computed({
  get: () => shown.value.length > 0 && shown.value.every((row) => row.enabled),
  set: (value: boolean) =>
    shown.value.forEach((row) => {
      row.enabled = value
    }),
})
function selectTab(value: 'configured' | 'remote') {
  tab.value = value
  query.value = ''
}
function discoverModels() {
  selectTab('remote')
  emit('discover')
}
function switchTab(event: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  selectTab(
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
function addManual() {
  const id = manualId.value.trim()
  if (!id || id.length > 150 || /[\s\x00-\x1f\x7f]/.test(id)) {
    manualError.value = '模型 ID 不能包含空格，且不超过 150 字符。'
    return
  }
  const existing = localRows.value.find((row) => row.upstream_model === id)
  if (existing) existing.enabled = true
  else
    localRows.value.push({
      upstream_model: id,
      name: id.slice(0, 100),
      sizes: suggestedImageSizeProfile(id) ?? ['auto'],
      max_images: 1,
      supports_reference: true,
      quality_options: [],
      background_options: [],
      enabled: true,
      is_default: false,
      configured: false,
      manual: true,
      missing: false,
      image_candidate: false,
    })
  selection.add(id)
  tab.value = 'configured'
  query.value = ''
  manualId.value = ''
  manualError.value = ''
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  dialog.value?.showModal()
  searchInput.value?.focus()
})
onUnmounted(() => {
  dialog.value?.close()
  if (opener?.isConnected) opener.focus()
})

useErrorToast(() => props.error)
useErrorToast(manualError)
</script>
<template>
  <dialog
    ref="dialog"
    class="admin-dialog channel-picker-dialog"
    aria-labelledby="draft-model-title"
    @cancel.prevent="emit('close')"
  >
    <div class="admin-dialog-layout">
      <header class="admin-dialog-header">
        <h2 id="draft-model-title">选择模型</h2>
        <button
          type="button"
          class="admin-icon-button"
          aria-label="关闭模型选择"
          @click="emit('close')"
        >
          <IconX />
        </button>
      </header>
      <div class="admin-dialog-body">
        <div class="channel-model-tabs" role="tablist" aria-label="模型来源" @keydown="switchTab">
          <button
            id="draft-configured-tab"
            type="button"
            role="tab"
            :tabindex="tab === 'configured' ? 0 : -1"
            :aria-selected="tab === 'configured'"
            aria-controls="draft-model-panel"
            @click="selectTab('configured')"
          >
            已添加
          </button>
          <button
            id="draft-remote-tab"
            type="button"
            role="tab"
            :tabindex="tab === 'remote' ? 0 : -1"
            :aria-selected="tab === 'remote'"
            aria-controls="draft-model-panel"
            @click="selectTab('remote')"
          >
            上游目录
          </button>
        </div>
        <div
          id="draft-model-panel"
          role="tabpanel"
          :aria-labelledby="tab === 'configured' ? 'draft-configured-tab' : 'draft-remote-tab'"
        >
          <div class="admin-catalog-toolbar">
            <label class="admin-search"
              ><IconSearch /><input
                ref="searchInput"
                v-model="query"
                placeholder="搜索名称或模型 ID"
                aria-label="搜索模型" /></label
            ><button type="button" class="admin-button" :disabled="loading" @click="discoverModels">
              <IconDownload />{{ loading ? '拉取中…' : '拉取模型' }}
            </button>
          </div>

          <div class="admin-catalog-summary">
            <StudioCheck v-model="allShown" :disabled="loading || !shown.length"
              >全选当前结果</StudioCheck
            ><span>已选 {{ count }} 个</span>
          </div>
          <div class="channel-picker-list" :aria-busy="loading">
            <div v-if="loading" class="admin-loading" role="status">
              <IconLoader2 class="admin-spin" />正在读取上游模型
            </div>
            <div v-for="row in shown" :key="row.upstream_model" class="channel-picker-row">
              <StudioCheck v-model="row.enabled">{{ row.upstream_model }}</StudioCheck><span
                v-if="row.name !== row.upstream_model"
                >{{ row.name }}</span
              >
            </div>
            <p v-if="!loading && !shown.length" class="admin-empty">
              {{
                query
                  ? '没有匹配的模型'
                  : tab === 'remote'
                    ? '点击“拉取模型”读取上游目录'
                    : '尚未添加模型'
              }}
            </p>
          </div>
          <div class="channel-manual-entry">
            <label class="admin-search"
              ><input
                v-model="manualId"
                aria-label="手动模型 ID"
                placeholder="手动输入模型 ID"
                maxlength="150"
                @keydown.enter.prevent="addManual" /></label
            ><button
              type="button"
              class="admin-button"
              :disabled="!manualId.trim() || loading"
              @click="addManual"
            >
              <IconPlus />添加
            </button>
          </div>
        </div>
      </div>
      <footer class="admin-dialog-footer">
        <button type="button" class="admin-button" @click="emit('close')">取消</button
        ><button
          type="button"
          class="admin-button admin-button-primary"
          :disabled="loading"
          @click="emit('apply', localRows)"
        >
          确认选择 · {{ count }}
        </button>
      </footer>
    </div>
  </dialog>
</template>
