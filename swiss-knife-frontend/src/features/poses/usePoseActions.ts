/** 姿势页面的导出与保存用例；编辑器只负责产出当前姿势快照。 */
import { onUnmounted, ref } from 'vue'
import type { Ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStudio } from '../../studio'
import type { PoseExport } from './render'

type PoseAction = 'use' | 'download'
interface ExportableEditor {
  createFile: () => Promise<PoseExport>
}

export function usePoseActions(editor: Ref<ExportableEditor | undefined>) {
  const studio = useStudio(),
    router = useRouter()
  const busy = ref(false),
    error = ref('')
  const urls = new Set<string>()
  const timers = new Set<ReturnType<typeof setTimeout>>()
  let live = true

  /**
   * 下载链接交给浏览器后延迟释放 URL；立即 revoke 会使部分浏览器来不及读取。
   * 离开页面时同时取消延时器和释放剩余 URL，避免后台保留图片内存。
   */
  function download(file: File) {
    const url = URL.createObjectURL(file)
    urls.add(url)
    const link = document.createElement('a')
    link.href = url
    link.download = file.name
    link.click()
    const timer = setTimeout(() => {
      URL.revokeObjectURL(url)
      urls.delete(url)
      timers.delete(timer)
    }, 1000)
    timers.add(timer)
  }

  /** 姿势追加为独立参考图；模型与参考图上限由统一工作台状态校验。 */
  async function action(kind: PoseAction) {
    if (busy.value) return
    if (kind !== 'download' && !studio.requireAccount()) return
    const owner = studio.session.value.user?.username
    busy.value = true
    error.value = ''
    try {
      const value = await editor.value?.createFile()
      if (!value || !live) return
      // PNG 编码可能跨越账号切换；旧账号发起的保存不能进入新账号空间。
      if (kind !== 'download' && owner !== studio.session.value.user?.username) return
      if (kind === 'use') {
        studio.setPoseReference(value.file, value.description)
        await router.push({ name: 'workspace' })
      } else download(value.file)
    } catch (cause) {
      studio.handleUnauthorized(cause)
      if (live) error.value = cause instanceof Error ? cause.message : '姿势图处理失败，请重试。'
    } finally {
      if (live) busy.value = false
    }
  }

  onUnmounted(() => {
    live = false
    timers.forEach(clearTimeout)
    urls.forEach((url) => URL.revokeObjectURL(url))
  })
  return { busy, error, action }
}
