<script setup lang="ts">
/** 独立渠道抽屉：配置和模型选择都属于会话草稿，原生 dialog 提供模态焦点约束。 */
import { onMounted, onUnmounted, ref } from 'vue'
import { IconChevronRight, IconServer2, IconX } from '@tabler/icons-vue'
import type { AdminChannel, CatalogModel } from '../types'
import { useChannelEditor } from '../useChannelEditor'
import ChannelFields from './ChannelFields.vue'
import DraftModelPicker from './DraftModelPicker.vue'
import '../../../styles/admin/channels.css'
const props = defineProps<{ item: AdminChannel | null }>()
const emit = defineEmits<{ close: []; saved: [message: string] }>()
const dialog = ref<HTMLDialogElement>()
const pickerOpen = ref(false)
const {
  draft,
  rows,
  loading,
  saving,
  error,
  directoryError,
  modelsChanged,
  selectedCount,
  loadConfigured,
  discover,
  save,
} = useChannelEditor(props.item, () => emit('saved', '已保存渠道。'))
let opener: HTMLElement | null = null
function close() {
  if (!saving.value) emit('close')
}
function applyModels(next: CatalogModel[]) {
  rows.value = next
  modelsChanged.value = true
  pickerOpen.value = false
}
function submit(event: SubmitEvent) {
  const form = event.currentTarget as HTMLFormElement
  if (!form.reportValidity()) return
  void save()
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
</script>
<template>
  <dialog
    ref="dialog"
    class="admin-dialog channel-editor-drawer"
    aria-labelledby="channel-editor-title"
    @cancel.prevent="close"
  >
    <form class="admin-dialog-layout" @submit.prevent="submit">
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
      <div class="admin-dialog-body">
        <fieldset class="admin-form-fields" :disabled="saving">
          <ChannelFields v-model="draft" :item="item" :busy="saving" />
        </fieldset>
        <section class="channel-model-section" aria-labelledby="channel-model-heading">
          <div>
            <h3 id="channel-model-heading">模型</h3>
            <span>{{ loading ? '正在读取…' : `已选 ${selectedCount} 个模型` }}</span>
          </div>
          <button
            type="button"
            class="admin-button"
            :disabled="saving || loading"
            @click="pickerOpen = true"
          >
            选择模型<IconChevronRight />
          </button>
        </section>
        <div v-if="rows.some((row) => row.enabled)" class="channel-selected-models">
          <span v-for="row in rows.filter((entry) => entry.enabled)" :key="row.upstream_model">{{
            row.name
          }}</span>
        </div>
        <p
          v-if="directoryError && !pickerOpen"
          class="admin-feedback admin-feedback-error"
          role="alert"
        >
          {{ directoryError }}
        </p>
        <p v-if="error" class="admin-feedback admin-feedback-error" role="alert">{{ error }}</p>
      </div>
      <footer class="admin-dialog-footer">
        <button type="button" class="admin-button" :disabled="saving" @click="close">取消</button
        ><button
          type="submit"
          class="admin-button admin-button-primary"
          :disabled="saving || loading"
        >
          {{ saving ? '保存中…' : '保存渠道' }}
        </button>
      </footer>
    </form>
  </dialog>
  <DraftModelPicker
    v-if="pickerOpen"
    :rows="rows"
    :loading="loading"
    :error="directoryError"
    @close="pickerOpen = false"
    @discover="discover"
    @apply="applyModels"
  />
</template>
