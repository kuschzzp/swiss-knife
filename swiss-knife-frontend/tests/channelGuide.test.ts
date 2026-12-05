/** 渠道参数说明必须覆盖当前界面字段，避免新增参数后帮助弹窗遗漏。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { CHANNEL_GUIDE } from '../src/features/admin/channelGuide.ts'

const items = CHANNEL_GUIDE.flatMap((section) => section.items)

test('every channel and model setting has a help entry', () => {
  const expected = [
    '渠道名称',
    '接口协议',
    'API 地址',
    'API Key',
    '路由优先级',
    '启用渠道',
    '搜索名称或模型 ID',
    '拉取模型 / 重新拉取',
    '未选模型 / 已选择 / 确定选择',
    '启用模型',
    '默认模型',
    '配置',
    '删除模型配置 / 移除模型草稿',
    '手动添加模型 / 上游模型 ID',
    '显示名称',
    '单次最多张数',
    '参考图上限',
    '可用尺寸',
    '添加画幅 / 添加尺寸',
    '支持参考图',
    '可选质量',
    '可选背景',
    '可用输出格式',
    '支持输出压缩率',
    '规划复杂度',
    '内容审核级别',
    '输入保真度',
    '遮罩图',
    '标记图',
    '允许任意合法尺寸',
    '应用配置',
    '保存渠道',
  ]
  const names = items.map((item) => item.name)
  for (const name of expected) assert.ok(names.includes(name), `缺少参数说明：${name}`)
  const mappings = {
    upstream_model: 'model',
    max_images: 'n',
    sizes: 'size',
    supports_reference: 'image / image[]',
    quality_options: 'quality',
    background_options: 'background',
    output_formats: 'output_format',
    supports_output_compression: 'output_compression',
    complexity_options: 'complexity',
    moderation_options: 'moderation',
    supports_input_fidelity: 'input_fidelity',
    supports_mask: 'mask',
    supports_markup: 'markup',
    supports_custom_size: 'size',
  }
  for (const [configKey, requestKey] of Object.entries(mappings)) {
    assert.equal(
      items.find((item) => item.configKey === configKey)?.requestKey,
      requestKey,
      `缺少或错误的英文字段映射：${configKey} → ${requestKey}`,
    )
  }
})

test('help entries are unique and always carry practical guidance', () => {
  const names = items.map((item) => item.name)
  assert.equal(new Set(names).size, names.length)
  for (const item of items) {
    assert.ok(item.description.length >= 30, `${item.name} 的说明过短`)
    assert.doesNotMatch(item.description, /\s{2,}/)
  }
  assert.ok(CHANNEL_GUIDE.every((section) => section.title && section.items.length))
})

test('key capability boundaries are documented', () => {
  const text = items
    .map((item) => [item.name, item.description, ...(item.details ?? [])].join('\n'))
    .join('\n')
  assert.match(text, /16 张/)
  assert.match(text, /50 MB/)
  assert.match(text, /100 MB/)
  assert.match(text, /3840x2160/)
  assert.match(text, /gpt-image-1-mini 只支持 low/)
  assert.match(text, /不能和标记图同时使用/)
  assert.match(text, /不按旧目录 quality_options 限制/)
  assert.match(text, /不按旧目录 background_options 限制/)
  assert.match(text, /数值越大越优先/)
  assert.match(text, /Gemini 最多 8 张/)
  assert.match(text, /0 是有效值/)
})
