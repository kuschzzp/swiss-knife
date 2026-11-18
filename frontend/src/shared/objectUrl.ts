/**
 * 浏览器对象地址的单一所有者，不依赖界面框架。
 * 通过注入创建/释放函数可验证资源生命周期，实际页面默认使用浏览器URL接口。
 */
export function createObjectUrlOwner(
  create: (blob: Blob) => string = (blob) => URL.createObjectURL(blob),
  revoke: (url: string) => void = (url) => URL.revokeObjectURL(url),
) {
  let current = ''

  /** 地址一经释放立即置空，允许组件清理与文件替换重复触发而不重复释放。 */
  function dispose() {
    if (current) revoke(current)
    current = ''
  }

  function replace(blob: Blob | null | undefined) {
    dispose()
    if (blob) current = create(blob)
    return current
  }

  return { replace, dispose }
}
