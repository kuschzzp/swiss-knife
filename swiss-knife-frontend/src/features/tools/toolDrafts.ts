/**
 * 图片工具的会话内草稿。只持有原始 File 和处理参数，不缓存 Blob URL 或处理结果。
 * 工具页仍可正常卸载；认证页返回时重新创建预览地址，退出/换号时统一清空。
 */
import { shallowReactive } from 'vue'
import type { Operation } from './operations.ts'

export interface ToolDraft {
  original: File | null
  scale: number
}

/** 每个 Studio 实例独立持有缓存，不写 localStorage，也不跨刷新或浏览器标签共享文件。 */
export function createToolDrafts() {
  const drafts = new Map<Operation, ToolDraft>()

  function forOperation(operation: Operation): ToolDraft {
    let draft = drafts.get(operation)
    if (!draft) {
      // File 保持原始对象身份，避免深层代理或复制二进制内容。
      draft = shallowReactive<ToolDraft>({ original: null, scale: 2 })
      drafts.set(operation, draft)
    }
    return draft
  }

  function clear() {
    // 原位清理使仍挂载的工具页同步失去旧账号原图；不能只清空 Map 留下页面的旧引用。
    for (const draft of drafts.values()) {
      draft.original = null
      draft.scale = 2
    }
  }

  return { forOperation, clear }
}
