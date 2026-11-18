/** 素材领域的固定分类与展示标签；与网络服务分离，供表单和列表共用。 */
export const assetKinds = [
  { value: 'person', label: '人物' },
  { value: 'product', label: '商品' },
  { value: 'scene', label: '场景' },
  { value: 'style', label: '风格' },
  { value: 'pose', label: '姿势' },
  { value: 'other', label: '其他' },
] as const

/** 后端新增的未知分类先按“其他”呈现，避免渲染空标签。 */
export const kindLabel = (kind: string) =>
  assetKinds.find((item) => item.value === kind)?.label || '其他'
