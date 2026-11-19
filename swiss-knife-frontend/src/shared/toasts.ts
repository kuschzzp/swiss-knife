/** 轻量成功反馈：统一顶部消息的寿命、去重和暂停规则，不让页面各自维护计时器。 */
import { readonly, ref } from 'vue'

export interface ToastMessage {
  id: number
  message: string
}

type PauseReason = 'pointer' | 'focus'
interface Lifetime {
  timer?: ReturnType<typeof setTimeout>
  deadline: number
  remaining: number
  paused: Set<PauseReason>
}

export const TOAST_DURATION = 3000
const MAX_TOASTS = 3

/** 独立工厂也供纯逻辑测试使用；生产环境只使用下方唯一实例。 */
export function createToastStore() {
  const messages = ref<ToastMessage[]>([])
  const revision = ref(0)
  const lifetimes = new Map<number, Lifetime>()
  let sequence = 0

  function dismiss(id: number) {
    const lifetime = lifetimes.get(id)
    if (!lifetime) return
    clearTimeout(lifetime.timer)
    lifetimes.delete(id)
    messages.value = messages.value.filter((message) => message.id !== id)
    revision.value++
  }

  function schedule(id: number, lifetime: Lifetime) {
    clearTimeout(lifetime.timer)
    lifetime.timer = undefined
    if (lifetime.paused.size) return
    lifetime.deadline = Date.now() + lifetime.remaining
    lifetime.timer = setTimeout(() => dismiss(id), lifetime.remaining)
  }

  function success(value: string) {
    const message = value.trim()
    if (!message) return
    const existing = messages.value.find((item) => item.message === message)
    if (existing) {
      const lifetime = lifetimes.get(existing.id)!
      lifetime.remaining = TOAST_DURATION
      schedule(existing.id, lifetime)
      // 即使文字没变也标记新反馈，让顶层显示容器更新层级并重新计时。
      revision.value++
      return
    }
    while (messages.value.length >= MAX_TOASTS) dismiss(messages.value[0].id)
    const id = ++sequence
    const lifetime: Lifetime = {
      deadline: 0,
      remaining: TOAST_DURATION,
      paused: new Set(),
    }
    lifetimes.set(id, lifetime)
    messages.value = [...messages.value, { id, message }]
    schedule(id, lifetime)
    revision.value++
  }

  /** 指针和键盘焦点分别暂停，离开其中一种状态不能提前恢复另一种暂停。 */
  function pause(id: number, reason: PauseReason = 'pointer') {
    const lifetime = lifetimes.get(id)
    if (!lifetime || lifetime.paused.has(reason)) return
    if (!lifetime.paused.size) {
      lifetime.remaining = Math.max(0, lifetime.deadline - Date.now())
      clearTimeout(lifetime.timer)
      lifetime.timer = undefined
    }
    lifetime.paused.add(reason)
  }

  function resume(id: number, reason: PauseReason = 'pointer') {
    const lifetime = lifetimes.get(id)
    if (!lifetime || !lifetime.paused.delete(reason) || lifetime.paused.size) return
    schedule(id, lifetime)
  }

  function clear() {
    lifetimes.forEach((lifetime) => clearTimeout(lifetime.timer))
    lifetimes.clear()
    messages.value = []
    revision.value++
  }

  return {
    messages: readonly(messages),
    revision: readonly(revision),
    success,
    dismiss,
    pause,
    resume,
    clear,
  }
}

const toasts = createToastStore()
export const toastMessages = toasts.messages
export const toastRevision = toasts.revision
export const toastSuccess = toasts.success
export const dismissToast = toasts.dismiss
export const pauseToast = toasts.pause
export const resumeToast = toasts.resume
export const clearToasts = toasts.clear

// 热更新销毁旧模块时也清理旧计时器，避免开发环境出现无法关闭的遗留提示。
if (import.meta.hot) import.meta.hot.dispose(clearToasts)
