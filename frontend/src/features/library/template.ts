/** 模板参数处理的纯函数：仅替换自有字段，不执行表达式，也不递归展开用户输入。 */
import type { LibraryItem, TemplateValues } from './types'

/** 仅接纳模板声明的变量，并按传入值、字段默认值、空字符串依次取值。 */
export function defaultValues(item: LibraryItem, initial: TemplateValues = {}): TemplateValues {
  return Object.fromEntries(
    item.fields.map((field) => [field.key, initial[field.key] ?? field.default ?? '']),
  )
}
/** 单次替换保留未知占位符，使用 hasOwn 防止读取对象原型属性。 */
export function renderTemplate(prompt: string, values: TemplateValues): string {
  // 变量值可能含有另一个占位符；原样保留，避免出现隐式递归或模板执行。
  return prompt.replace(/\{\{([^{}]+)\}\}/gu, (match, key: string) =>
    Object.hasOwn(values, key.trim()) ? values[key.trim()] : match,
  )
}

export interface PromptSegment {
  text: string
  kind: 'text' | 'parameter' | 'reference'
}

/** 仅标记来源已有的占位区域；所有片段都交给 Vue 文本插值，绝不解释 HTML。 */
export function promptSegments(prompt: string): PromptSegment[] {
  const pattern =
    /\{argument\s+name=[\s\S]*?\}|\{\{[^{}\n]+\}\}|\[[^\[\]\n]{1,300}\]|\{[^{}\n":]{1,100}\}/gu
  const segments: PromptSegment[] = []
  let cursor = 0
  for (const match of prompt.matchAll(pattern)) {
    const index = match.index
    if (index > cursor) segments.push({ text: prompt.slice(cursor, index), kind: 'text' })
    // 英文方括号标题是正文结构，不能把 [STYLE] 等章节名误标成待填参数。
    const heading =
      /^\[(?:STYLE|LAYOUT|STRUCTURE|LIGHTING|COMPOSITION|BACKGROUND|OUTPUT|DETAILS|COLOR|CAMERA|QUALITY|CONSTRAINTS)\]$/u.test(
        match[0],
      )
    segments.push({
      text: match[0],
      kind: heading
        ? 'text'
        : /参考图|自拍|用户图像|上传|reference|input[_ ]?(?:image|photo)|user[_ ]?photo/iu.test(
              match[0],
            )
          ? 'reference'
          : 'parameter',
    })
    cursor = index + match[0].length
  }
  if (cursor < prompt.length) segments.push({ text: prompt.slice(cursor), kind: 'text' })
  return segments
}
/** 来源链接只允许浏览器可打开的 HTTP(S)，拒绝脚本协议和内嵌认证信息。 */
export function safeSourceUrl(value: string): string | undefined {
  try {
    const url = new URL(value)
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password
      ? url.href
      : undefined
  } catch {
    return undefined
  }
}
