/** 多图上传、拖放与预览生命周期；任一文件无效时整批保留原草稿。 */
import { computed, onScopeDispose, ref, watch } from 'vue'
import type { Ref } from 'vue'
import type { StudioContext } from '../../studio.ts'
import { referenceLimit } from '../../domain/generation.ts'

export function useReferenceInput(studio: StudioContext, busy: Ref<boolean>, error: Ref<string>) {
  const referenceInput = ref<HTMLInputElement | null>(null)
  const dragActive = ref(false)
  const urls = new Map<string, { file: File; url: string }>()
  const referencePreviews = ref<{ id: string; url: string; name: string; source: string }[]>([])
  const currentReferenceLimit = computed(() => referenceLimit(studio.selectedModel.value))

  watch(
    () => studio.draft.references.map((reference) => ({ ...reference })),
    (references) => {
      for (const [id, preview] of urls) {
        if (
          !references.some((reference) => reference.id === id && reference.file === preview.file)
        ) {
          URL.revokeObjectURL(preview.url)
          urls.delete(id)
        }
      }
      referencePreviews.value = references.map((reference) => {
        let preview = urls.get(reference.id)
        if (!preview) {
          preview = { file: reference.file, url: URL.createObjectURL(reference.file) }
          urls.set(reference.id, preview)
        }
        return {
          id: reference.id,
          url: preview.url,
          name: reference.file.name,
          source: reference.source,
        }
      })
    },
    { immediate: true, flush: 'sync' },
  )
  onScopeDispose(() => {
    for (const preview of urls.values()) URL.revokeObjectURL(preview.url)
    urls.clear()
  })

  function setReferences(files: Iterable<File>) {
    if (busy.value || !studio.requireAccount()) return
    try {
      studio.appendReferences(Array.from(files, (file) => ({ file, source: 'upload' as const })))
      error.value = ''
    } catch (cause) {
      error.value = (cause as Error).message
    }
  }

  function referenceChanged(event: Event) {
    const input = event.target as HTMLInputElement
    if (input.files) setReferences(Array.from(input.files))
    // 清空文件输入值，允许用户再次选择同名同路径文件并触发 change。
    input.value = ''
  }

  function dragReference(event: DragEvent) {
    if (!event.dataTransfer?.types.includes('Files')) return
    event.preventDefault()
    dragActive.value = !busy.value
  }

  function dropReference(event: DragEvent) {
    if (!event.dataTransfer?.types.includes('Files')) return
    event.preventDefault()
    dragActive.value = false
    setReferences(Array.from(event.dataTransfer.files))
  }

  function removeReference(id: string) {
    if (busy.value) return
    studio.removeReference(id)
    error.value = ''
  }

  return {
    referenceInput,
    referencePreviews,
    currentReferenceLimit,
    setReferences,
    removeReference,
    dragActive,
    referenceChanged,
    dragReference,
    dropReference,
  }
}
