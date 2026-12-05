<script setup lang="ts">
/**
 * 通用图片预览弹窗：父组件持有选中的图片地址，组件只处理展示与焦点恢复。
 * 基于 ElDialog，关闭按钮为右上角裸 X；背景点击与 ESC 由 ElDialog 处理。
 */
import { nextTick, ref, watch } from 'vue'
import { IconDownload, IconEdit, IconExternalLink } from '@tabler/icons-vue'
import StudioDialog from './StudioDialog.vue'

const props = defineProps<{
  url: string | null
  download?: string
  filename?: string
  label: string
  showTitle?: boolean
  openInNewTab?: boolean
  editable?: boolean
  editBusy?: boolean
}>()
const emit = defineEmits<{ close: []; edit: [] }>()
const visible = ref(false)
let trigger: HTMLElement | null = null
watch(
  () => props.url,
  async (url) => {
    await nextTick()
    if (url) {
      trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
      visible.value = true
    } else visible.value = false
  },
  { immediate: true },
)
function handleClose() {
  visible.value = false
  emit('close')
  trigger?.focus()
  trigger = null
}
</script>

<template>
  <StudioDialog
    append-to-body
    v-model="visible"
    :title="props.showTitle === false ? '' : props.label"
    :aria-label="props.label"
    :show-close="true"
    :close-on-click-modal="true"
    :close-on-press-escape="true"
    align-center
    width="1080px"
    @close="handleClose"
  >
    <div class="viewer-image">
      <img v-if="url" :src="url" :alt="props.label" />
    </div>
    <template v-if="download || editable || (url && props.openInNewTab)" #footer>
      <a
        v-if="url && props.openInNewTab"
        class="el-button el-button--default el-button--small"
        :href="url"
        target="_blank"
        rel="noopener noreferrer"
      >
        <IconExternalLink aria-hidden="true" />新标签页打开
      </a>
      <ElButton
        v-if="editable"
        type="primary"
        size="small"
        :loading="editBusy"
        @click="emit('edit')"
      >
        <IconEdit />{{ editBusy ? '正在读取原图…' : '编辑图片' }}
      </ElButton>
      <a
        v-if="download"
        :href="download"
        :download="filename || ''"
        class="el-button el-button--default el-button--small"
      >
        <IconDownload /> 下载原图
      </a>
    </template>
  </StudioDialog>
</template>

<style scoped>
.viewer-image {
  border-radius: var(--control-radius);
  background: var(--panel);
  overflow: hidden;
  min-height: 0;
}
.viewer-image img {
  width: 100%;
  object-fit: contain;
  background: var(--panel);
  display: block;
  max-height: min(72dvh, 900px);
}
</style>
