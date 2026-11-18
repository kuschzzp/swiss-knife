/** 生成图片转为编辑草稿：原图追加到参考列表，辅助图片始终保留。 */
import { computed, onScopeDispose, ref, watch } from 'vue'
import type { Ref } from 'vue'
import type { JobImage } from '../../domain/types.ts'
import { ApiError } from '../../shared/http.ts'
import type { StudioContext } from '../../studio.ts'

/** 仅按图片标识访问本站鉴权接口，不采信结果中的外部图片地址。 */
export async function loadEditImage(image: JobImage): Promise<File> {
  const response = await fetch(`/api/images/${encodeURIComponent(String(image.id))}/`, {
    credentials: 'same-origin',
    signal: AbortSignal.timeout(30_000),
  }).catch(() => {
    throw new ApiError('原图读取中断，请重试。', 0)
  })
  if (!response.ok)
    throw new ApiError(
      response.status === 404
        ? '这张图片已过期或无法访问，请选择其他图片。'
        : '无法读取原图，请重试。',
      response.status,
    )
  const blob = await response.blob()
  const extension = { 'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp' }[blob.type]
  if (!extension || !blob.size || blob.size > 10 * 1024 * 1024)
    throw new Error('原图需为 PNG、JPEG 或 WebP，且不超过 10 MB。')
  return new File([blob], `编辑原图.${extension}`, { type: blob.type })
}

export function useImageEdit(
  studio: StudioContext,
  error: Ref<string>,
  afterApply: () => void | Promise<unknown>,
  blocked: Ref<boolean> = ref(false),
) {
  const editBusy = ref(false)
  const pendingEdit = ref<JobImage | null>(null)
  const editing = computed(() => !!studio.draft.editSource)
  let revision = 0
  let request = 0
  let disposed = false
  // 同步追踪包括参数在内的草稿变化；下载等待期间的新输入优先于旧请求。
  watch(studio.draft, () => revision++, { deep: true, flush: 'sync' })
  watch(
    () => studio.session.value.user?.username,
    () => {
      request++
      pendingEdit.value = null
      editBusy.value = false
    },
    { flush: 'sync' },
  )
  onScopeDispose(() => {
    disposed = true
    request++
  })

  function cancelEditSelection() {
    request++
    pendingEdit.value = null
    editBusy.value = false
    error.value = ''
  }

  async function editImage(image: JobImage, confirmed = false) {
    if (editBusy.value || blocked.value || !studio.requireAccount()) return
    if (!confirmed && studio.draft.prompt.trim()) {
      error.value = ''
      pendingEdit.value = image
      return
    }
    const owner = studio.session.value.user?.username
    const version = studio.identityVersion()
    const sameOwner = () =>
      owner === studio.session.value.user?.username && version === studio.identityVersion()
    const before = revision
    const current = ++request
    editBusy.value = true
    error.value = ''
    try {
      const file = await loadEditImage(image)
      if (disposed || current !== request || !sameOwner()) return
      if (before !== revision || blocked.value) {
        pendingEdit.value = null
        error.value = '当前草稿已更新，请重新点击“编辑图片”。'
        return
      }
      const { draft } = studio
      const [reference] = studio.appendReferences([{ file, source: 'edit' }])
      Object.assign(draft, {
        prompt: '',
        templateRequiresReference: true,
        requiredReferenceCount: 0,
        libraryItemId: null,
        templateValues: {},
        libraryNotice: '',
        editSource: { imageId: String(image.id), referenceId: reference!.id },
      })
      pendingEdit.value = null
      await afterApply()
    } catch (cause) {
      if (disposed || current !== request || !sameOwner()) return
      studio.handleUnauthorized(cause)
      error.value = (cause as Error).message
    } finally {
      if (current === request) editBusy.value = false
    }
  }

  /** 取消编辑保留修改文字，仅解除原图和必填约束。 */
  function leaveImageEdit() {
    const source = studio.draft.editSource
    if (source) studio.removeReference(source.referenceId)
    studio.draft.editSource = null
    studio.draft.templateRequiresReference = false
    error.value = ''
  }

  return { editBusy, pendingEdit, editing, editImage, cancelEditSelection, leaveImageEdit }
}
