/** 保留错误状态供重试/身份判断使用，视觉反馈统一进入顶层消息容器。 */
import { toValue, watch } from 'vue'
import type { MaybeRefOrGetter } from 'vue'
import { ERROR_TOAST_DURATION, toastError, toastInfo } from './toasts.ts'

export function useErrorToast(
  source: MaybeRefOrGetter<string | null | undefined>,
  duration: MaybeRefOrGetter<number> = ERROR_TOAST_DURATION,
) {
  return watch(
    () => toValue(source),
    (value) => {
      if (value?.trim()) toastError(value, toValue(duration))
    },
    { immediate: true, flush: 'sync' },
  )
}

export function useInfoToast(source: MaybeRefOrGetter<string | null | undefined>) {
  return watch(
    () => toValue(source),
    (value) => {
      if (value?.trim()) toastInfo(value)
    },
    { immediate: true, flush: 'sync' },
  )
}
