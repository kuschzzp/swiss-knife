/** 前后台导航共用：桌面状态记忆，窄屏抽屉的焦点、滚动锁及断点清理。 */
import { nextTick, onMounted, onScopeDispose, ref, useTemplateRef, watch } from 'vue'
import type { ButtonInstance } from 'element-plus'

export function useSideNavigation(storageKey: string, breakpoint: number) {
  const collapsed = ref(false)
  try {
    collapsed.value = localStorage.getItem(storageKey) === 'collapsed'
  } catch {
    /* 隐私模式仍可临时折叠。 */
  }
  const open = ref(false)
  const narrowScreen = ref(false)
  const navToggle = useTemplateRef<ButtonInstance>('navToggle')
  const navClose = useTemplateRef<ButtonInstance>('navClose')
  let mediaQuery: MediaQueryList | undefined
  let previousOverflow: string | undefined
  function resizeNavigation() {
    narrowScreen.value = Boolean(mediaQuery?.matches)
    open.value = false
  }
  function toggleNavigation() {
    if (narrowScreen.value) open.value = !open.value
    else collapsed.value = !collapsed.value
  }
  function focusMobileNavigation(event: TransitionEvent) {
    if (open.value && !(event.currentTarget as HTMLElement).contains(document.activeElement))
      navClose.value?.ref?.focus({ preventScroll: true })
  }
  function trapNavigation(event: KeyboardEvent) {
    if (!open.value || event.key !== 'Tab') return
    const links = [
      ...(event.currentTarget as HTMLElement).querySelectorAll<HTMLElement>(
        'a[href], button:not(:disabled)',
      ),
    ].filter((element) => element.getClientRects().length)
    const first = links[0],
      last = links[links.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last?.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first?.focus()
    }
  }
  watch(collapsed, (value) => {
    try {
      localStorage.setItem(storageKey, value ? 'collapsed' : 'expanded')
    } catch {
      /* 无存储权限时保留当前会话状态。 */
    }
  })
  watch(open, async (value) => {
    if (value) {
      previousOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
    } else if (previousOverflow !== undefined) {
      document.body.style.overflow = previousOverflow
      previousOverflow = undefined
    }
    await nextTick()
    if (value && open.value) navClose.value?.ref?.focus()
    else if (!value) navToggle.value?.ref?.focus()
  })
  onMounted(() => {
    mediaQuery = window.matchMedia(`(max-width: ${breakpoint}px)`)
    resizeNavigation()
    mediaQuery.addEventListener('change', resizeNavigation)
  })
  onScopeDispose(() => {
    mediaQuery?.removeEventListener('change', resizeNavigation)
    if (previousOverflow !== undefined) document.body.style.overflow = previousOverflow
  })
  return { collapsed, open, narrowScreen, toggleNavigation, focusMobileNavigation, trapNavigation }
}
