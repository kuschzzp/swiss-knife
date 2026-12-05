<script setup lang="ts">
/**
 * 素材领域通用对话框，基于 ElDialog 统一焦点恢复与嵌套弹窗的关闭行为。
 * ElDialog 提供右上角裸 X 关闭按钮、背景遮罩与 ESC 关闭；本组件补充触发器焦点恢复。
 */
import { onMounted, onUnmounted, ref, useId } from 'vue'
import StudioDialog from '../../../components/StudioDialog.vue'

withDefaults(
  defineProps<{ title: string; busy?: boolean; wide?: boolean; fullscreen?: boolean }>(),
  {
    busy: false,
    wide: false,
    fullscreen: false,
  },
)
const emit = defineEmits<{ close: [] }>()
const titleId = `library-dialog-${useId()}`
const visible = ref(false)
let opener: HTMLElement | null = null

onMounted(() => {
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  visible.value = true
})
function handleClose() {
  visible.value = false
  emit('close')
}
onUnmounted(() => {
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <StudioDialog
    append-to-body
    class="library-shell-dialog"
    v-model="visible"
    :title="title"
    :show-close="!busy"
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :fullscreen="fullscreen"
    :width="wide ? '1080px' : '690px'"
    align-center
    :aria-labelledby="titleId"
    @close="handleClose"
  >
    <template #header>
      <div class="library-dialog-header-row">
        <h2 :id="titleId" class="library-dialog-title">{{ title }}</h2>
        <div class="library-dialog-header-actions">
          <slot name="header-actions" />
        </div>
      </div>
    </template>
    <div class="library-dialog-content"><slot /></div>
    <template v-if="$slots.footer" #footer>
      <slot name="footer" />
    </template>
  </StudioDialog>
</template>

<style scoped>
.library-dialog-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-width: 0;
}
.library-dialog-title {
  font-size: 16px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.library-dialog-header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}
.library-dialog-content {
  min-width: 0;
}
</style>
<style>
.library-shell-dialog > .el-dialog__body {
  padding: 0;
}
</style>
