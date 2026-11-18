/**
 * 管理浏览器 Blob 预览地址的生命周期。
 *
 * Blob URL 会持有文件内存，替换图片与离开页面时都必须释放。
 * 将这项责任集中在此处，调用组件只需维护文件本身，无需手动配对 create/revoke。
 */
import { onUnmounted, ref, watch } from 'vue'
import type { Ref } from 'vue'
import { createObjectUrlOwner } from './objectUrl.ts'

export function useObjectUrl(source: Readonly<Ref<Blob | null | undefined>>) {
  const url = ref('')
  const owner = createObjectUrlOwner()

  watch(
    source,
    (file) => {
      url.value = owner.replace(file)
    },
    { immediate: true, flush: 'sync' },
  )

  onUnmounted(owner.dispose)
  return url
}
