<script setup lang="ts">
/** 素材领域通用原生对话框，统一焦点恢复、滚动锁与嵌套弹窗的关闭行为。 */
import { onMounted, onUnmounted, ref, useId } from 'vue'
import { IconX } from '@tabler/icons-vue'
withDefaults(
  defineProps<{ title: string; busy?: boolean; wide?: boolean; fullscreen?: boolean }>(),
  {
    busy: false,
    wide: false,
    fullscreen: false,
  },
)
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement>()
const titleId = `library-dialog-${useId()}`
let opener: HTMLElement | null = null
let previousOverflow = ''
// 保存进入弹窗前的滚动状态；嵌套弹窗关闭时恢复上一层，而不是强制解除所有滚动锁。
onMounted(() => {
  opener = document.activeElement as HTMLElement | null
  previousOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  dialog.value?.showModal()
})
// 仅当触发器仍在文档中时恢复焦点，避免路由离开后聚焦已销毁元素。
onUnmounted(() => {
  dialog.value?.close()
  document.body.style.overflow = previousOverflow
  if (opener?.isConnected) opener.focus()
})
</script>
<template>
  <dialog
    ref="dialog"
    class="library-dialog"
    :class="{ 'library-dialog-wide': wide, 'library-dialog-fullscreen': fullscreen }"
    :aria-labelledby="titleId"
    @cancel.prevent="!busy && emit('close')"
  >
    <header class="library-dialog-header">
      <h2 :id="titleId">{{ title }}</h2>
      <div class="library-dialog-header-actions">
        <slot name="header-actions" />
        <button
          class="icon-button"
          type="button"
          aria-label="关闭素材面板"
          :disabled="busy"
          @click="emit('close')"
        >
          <IconX />
        </button>
      </div>
    </header>
    <div class="library-dialog-content"><slot /></div>
    <!-- 主操作不参与正文滚动，长图、长文稿和短屏都能随时确认。 -->
    <footer v-if="$slots.footer" class="library-dialog-footer"><slot name="footer" /></footer>
  </dialog>
</template>
<style scoped>
.library-dialog {
  width: min(690px, calc(100vw - 32px));
  max-height: calc(100dvh - 36px);
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 12px;
  color: var(--ink);
  background: #fff;
  box-shadow: 0 24px 90px #11171916;
  overflow: hidden;
}
.library-dialog[open] {
  display: flex;
  flex-direction: column;
  animation: library-dialog-enter 0.2s var(--motion-ease);
}
.library-dialog-wide {
  width: min(1080px, calc(100vw - 32px));
}
.library-dialog.library-dialog-fullscreen {
  width: calc(100vw - 16px);
  height: calc(100dvh - 16px);
  max-height: calc(100dvh - 16px);
  border-radius: 12px;
}
.library-dialog::backdrop {
  background: #11171955;
  backdrop-filter: blur(3px);
}
.library-dialog-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex: none;
  min-width: 0;
  padding: 17px 22px;
  border-bottom: 1px solid var(--line);
}
.library-dialog-header h2 {
  font-size: 16px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.library-dialog-header button {
  flex: none;
}
.library-dialog-header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
}
.library-dialog-content {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
}
.library-dialog-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 10px;
  flex: none;
  min-width: 0;
  padding: 16px 22px max(16px, env(safe-area-inset-bottom));
  border-top: 1px solid var(--line);
  background: #fff;
}
@keyframes library-dialog-enter {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
}
@media (max-width: 540px) {
  .library-dialog,
  .library-dialog-wide {
    width: calc(100vw - 16px);
    max-height: calc(100dvh - 16px);
    border-radius: 12px;
  }
  .library-dialog-header {
    padding: 13px 16px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .library-dialog[open] {
    animation: none;
  }
}
</style>
