/** 灵感管理表单的纯函数规则；不依赖 Vue、网络或浏览器文件读取。 */
import type { AdminLibraryItem, LibraryEditDraft } from './types'

export const MAX_IMPORT_BYTES = 4 * 1024 * 1024
export const MAX_IMPORT_RECORDS = 200

/**
 * 创建编辑副本，确保取消编辑不会更改列表中的原始条目。
 * 字段选项数组也必须复制，否则后续扩展选项编辑时会共享可变引用。
 */
export function createLibraryEditDraft(item: AdminLibraryItem): LibraryEditDraft {
  return {
    title: item.title,
    description: item.description,
    category: item.category,
    prompt: item.prompt,
    fields: item.fields.map((field) => ({
      ...field,
      ...(field.options ? { options: [...field.options] } : {}),
      required: !!field.required,
    })),
  }
}

/**
 * 支持规范化数组或 CLI 报告中的 records 数组。
 * 此处只限制批次结构；字段、变量和来源地址仍由服务端统一严格校验。
 */
export function parseLibraryImport(content: string): unknown[] {
  const parsed: unknown = JSON.parse(content)
  const records = Array.isArray(parsed)
    ? parsed
    : parsed && typeof parsed === 'object' && 'records' in parsed
      ? parsed.records
      : undefined
  if (!Array.isArray(records) || !records.length || records.length > MAX_IMPORT_RECORDS) {
    throw new Error('每次导入1到200条规范化素材。')
  }
  return records
}
