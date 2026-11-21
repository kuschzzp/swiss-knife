<script setup lang="ts">
/**
 * 通用图片预览弹窗：父组件持有选中的图片地址，组件只处理展示与焦点恢复。
 */
import { nextTick, ref, watch } from 'vue'
import { IconDownload, IconEdit, IconX } from '@tabler/icons-vue'

const props = defineProps<{
  url: string | null
  download?: string
  filename?: string
  label: string
  editable?: boolean
  editBusy?: boolean
}>()
const emit = defineEmits<{ close: []; edit: [] }>()
const dialog = ref<HTMLDialogElement | null>(null)
let trigger: HTMLElement | null = null
watch(
  () => props.url,
  async (url) => {
    await nextTick()
    if (url && !dialog.value?.open) {
      trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
      dialog.value?.showModal()
    } else if (!url) {
      dialog.value?.close()
      trigger?.focus()
      trigger = null
    }
  },
)
</script>

<template>
  <dialog
    ref="dialog"
    class="modal image-viewer"
    aria-label="图片预览"
    @cancel.prevent="emit('close')"
    @click.self="emit('close')"
  >
    <div class="viewer-content">
      <div class="viewer-toolbar">
        <h2>{{ label }}</h2>
        <div class="button-row">
          <button
            class="icon-button"
            type="button"
            aria-label="关闭图片预览"
            @click="emit('close')"
          >
            <IconX />
          </button>
        </div>
      </div>
      <div class="viewer-image"><img v-if="url" :src="url" :alt="label" /></div>
      <footer v-if="download || editable" class="viewer-footer">
        <button
          v-if="editable"
          class="button primary"
          type="button"
          :disabled="editBusy"
          @click="emit('edit')"
        >
          <IconEdit />{{ editBusy ? '正在读取原图…' : '编辑图片' }}
        </button>
        <a v-if="download" :href="download" :download="filename || ''" class="button secondary"
          ><IconDownload /> 下载原图</a
        >
      </footer>
    </div>
  </dialog>
</template>

<style scoped>
.image-viewer {
  width: min(1080px, calc(100vw - 32px));
  border-radius: var(--radius);
  border-color: var(--line);
  background: var(--white);
  color: var(--ink);
  box-shadow: var(--floating-shadow);
  max-height: calc(100dvh - 26px);
  overflow: hidden;
}
.viewer-content {
  padding: 16px;
  display: flex;
  flex-direction: column;
  max-height: calc(100dvh - 54px);
  min-height: 0;
}
.viewer-toolbar,
.viewer-footer {
  flex: none;
}
.viewer-toolbar h2 {
  font-size: 16px;
  font-weight: 600;
  min-width: 0;
  overflow-wrap: anywhere;
}
.viewer-image {
  border-radius: var(--control-radius);
  background: var(--panel);
  min-height: 0;
  overflow: auto;
}
.viewer-image img {
  width: 100%;
  object-fit: contain;
  background: var(--panel);
  display: block;
  max-height: min(72dvh, 900px);
}
.viewer-footer {
  display: flex;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 16px;
}
</style>
