/**
 * 生图请求的幂等标识管理，不依赖 Vue、路由或网络。
 *
 * 同一份参数和同一个参考图对象重试时复用标识，防止响应丢失导致重复提交。
 * 不能仅以文件名判断参考图：两张不同图片可能同名。
 */
export function createSubmissionTracker<Reference>(createId: () => string) {
  let previous: { signature: string; references: readonly Reference[]; id: string } | undefined

  /** 字段顺序由请求构造器固定；比较内容与文件身份后决定是否生成新标识。 */
  function requestIdFor(
    fields: Record<string, string>,
    reference: Reference | readonly Reference[],
  ) {
    const signature = JSON.stringify(fields)
    const references = Array.isArray(reference) ? reference : [reference as Reference]
    if (
      previous?.signature !== signature ||
      previous.references.length !== references.length ||
      previous.references.some((file, index) => file !== references[index])
    ) {
      previous = { signature, references: [...references], id: createId() }
    }
    return previous.id
  }

  /** 成功提交、明确的幂等冲突或新建草稿后，后续操作应使用新的标识。 */
  function reset() {
    previous = undefined
  }

  return { requestIdFor, reset }
}
