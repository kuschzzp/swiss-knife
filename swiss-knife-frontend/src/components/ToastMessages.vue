<script setup lang="ts">
/** 全站顶部反馈消息；原生顶层弹层保证管理对话框打开时仍可见，不抢走操作焦点。 */
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  IconCircleCheckFilled,
  IconAlertCircleFilled,
  IconInfoCircleFilled,
  IconX,
} from '@tabler/icons-vue'
import {
  clearToasts,
  dismissToast,
  pauseToast,
  resumeToast,
  toastMessages,
  toastRevision,
} from '../shared/toasts'

const layer = ref<HTMLElement>()
const target = ref<HTMLElement | string>('body')
const topLayer = typeof HTMLElement !== 'undefined' && 'showPopover' in HTMLElement.prototype
let observer: MutationObserver | undefined
let mounted = false
let scheduled = false
let raise = false

/** 模态对话框外的内容会变为 inert；反馈挂在当前模态内，再升入 top layer 才可点击关闭。 */
function currentHost() {
  const focused = document.activeElement?.closest<HTMLDialogElement>('dialog[open]')
  return (
    focused ||
    [...document.querySelectorAll<HTMLDialogElement>('dialog[open]')].at(-1) ||
    document.body
  )
}

function sync(force = false) {
  raise ||= force
  if (!mounted || scheduled) return
  scheduled = true
  void nextTick(async () => {
    scheduled = false
    if (!mounted) return
    target.value = currentHost()
    await nextTick()
    if (!mounted || !layer.value?.isConnected || !topLayer) return
    const visible = layer.value.matches(':popover-open')
    if (visible && raise) layer.value.hidePopover()
    raise = false
    if (!layer.value.matches(':popover-open')) layer.value.showPopover()
  })
}

function blur(event: FocusEvent, id: number) {
  if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node | null))
    resumeToast(id, 'focus')
}

watch(toastRevision, () => sync(true))
onMounted(() => {
  mounted = true
  observer = new MutationObserver(() => {
    if (toastMessages.value.length) sync()
  })
  // 对话框关闭、卸载或随后打开时重新选择挂载点，避免提示随原对话框消失或被遮住。
  observer.observe(document.body, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ['open'],
  })
  sync()
})
onUnmounted(() => {
  mounted = false
  observer?.disconnect()
  if (topLayer && layer.value?.matches(':popover-open')) layer.value.hidePopover()
  clearToasts()
})
</script>

<template>
  <Teleport :to="target">
    <div
      v-if="toastMessages.length"
      ref="layer"
      class="toast-layer"
      :popover="topLayer ? 'manual' : undefined"
      aria-live="polite"
      aria-relevant="additions text"
      aria-atomic="false"
    >
      <TransitionGroup name="toast" tag="div" class="toast-stack">
        <div
          v-for="item in toastMessages"
          :key="item.id"
          class="toast-message"
          :class="`toast-${item.tone}`"
          :role="item.tone === 'error' ? 'alert' : 'status'"
          @pointerenter="pauseToast(item.id, 'pointer')"
          @pointerleave="resumeToast(item.id, 'pointer')"
          @focusin="pauseToast(item.id, 'focus')"
          @focusout="blur($event, item.id)"
        >
          <component
            :is="
              item.tone === 'error'
                ? IconAlertCircleFilled
                : item.tone === 'info'
                  ? IconInfoCircleFilled
                  : IconCircleCheckFilled
            "
            class="toast-success-icon"
            aria-hidden="true"
          />
          <span>{{ item.message }}</span>
          <ElButton
            link
            class="studio-action toast-close"
            aria-label="关闭提示"
            @click="dismissToast(item.id)"
          >
            <IconX aria-hidden="true" />
          </ElButton>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.toast-layer {
  position: fixed;
  inset: auto;
  top: max(20px, calc(env(safe-area-inset-top) + 12px));
  left: 50%;
  transform: translateX(-50%);
  z-index: 10000;
  width: max-content;
  max-width: calc(100vw - 32px);
  padding: 0;
  margin: 0;
  border: 0;
  background: transparent;
  color: var(--ink);
  overflow: visible;
  pointer-events: none;
}
.toast-layer::backdrop {
  background: transparent;
  pointer-events: none;
}
.toast-stack {
  display: grid;
  justify-items: center;
  gap: 10px;
}
.toast-message {
  display: flex;
  align-items: center;
  gap: 10px;
  width: max-content;
  max-width: min(460px, calc(100vw - 32px));
  min-height: 48px;
  padding: 8px 8px 8px 16px;
  border: 1px solid var(--line);
  border-radius: var(--control-radius);
  background: var(--white);
  box-shadow: var(--floating-shadow);
  pointer-events: auto;
  font-size: 14px;
  line-height: 1.5;
}
.toast-message > span {
  min-width: 0;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
  max-height: min(40dvh, 260px);
  overflow-y: auto;
}
.toast-success-icon {
  flex: none;
  width: 21px;
  height: 21px;
  color: var(--success);
}
.toast-close {
  display: grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.toast-error .toast-success-icon {
  color: var(--danger);
}
.toast-info .toast-success-icon {
  color: var(--accent);
}
.toast-error {
  border-color: #e4cdd0;
}
.toast-close:hover {
  color: var(--ink);
  background: var(--panel);
}
.toast-close:focus-visible {
  outline: 2px solid var(--focus-ring);
  outline-offset: 2px;
}
.toast-close svg {
  width: 16px;
  height: 16px;
}
.toast-enter-active,
.toast-leave-active {
  transition:
    opacity 0.16s ease,
    transform 0.16s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}
@media (prefers-reduced-motion: reduce) {
  .toast-enter-active,
  .toast-leave-active {
    transition: none;
  }
}
</style>
