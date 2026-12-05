/** 渠道草稿回归：目录读取无配置写入，失败保留选择，分步保存重试不重复创建。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { nextTick } from 'vue'
import { useChannelEditor, modelSettingsError } from '../src/features/admin/useChannelEditor.ts'
import type { CatalogModel, ProtocolCapabilities } from '../src/features/admin/types.ts'
const row = (id = 'image-model'): CatalogModel => ({
  upstream_model: id,
  name: id,
  sizes: ['auto'],
  max_images: 1,
  enabled: true,
  is_default: false,
  supports_reference: true,
  quality_options: [],
  background_options: [],
  output_formats: ['png'],
  supports_output_compression: false,
  complexity_options: [],
  moderation_options: [],
  supports_input_fidelity: false,
  supports_mask: false,
  supports_markup: false,
  supports_custom_size: false,
  max_references: 0,
  configured: false,
  missing: false,
  image_candidate: true,
})
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
function harness(context: import('node:test').TestContext) {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: 'csrftoken=csrf' },
  })
  context.after(() => {
    if (descriptor) Object.defineProperty(globalThis, 'document', descriptor)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(console, 'warn', () => undefined)
  let saved = 0
  const state = useChannelEditor(null, () => saved++)
  Object.assign(state.draft.value, {
    name: '草稿渠道',
    base_url: 'https://gateway.test/v1',
    api_key: 'draft-secret',
  })
  return { ...state, saved: () => saved }
}
test('未保存渠道只读取目录，发现请求不包含名称或其他写入字段', async (context) => {
  const calls: { path: string; body: object }[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    calls.push({ path: String(path), body: JSON.parse(String(init?.body)) })
    return json({ models: [row()], source: 'remote', notice: '' })
  })
  const state = harness(context)
  await nextTick()
  await state.discover()
  assert.equal(calls.length, 1)
  assert.equal(calls[0].path, '/api/admin/channels/discover/')
  assert.deepEqual(calls[0].body, {
    protocol: 'openai',
    base_url: 'https://gateway.test/v1',
    api_key: 'draft-secret',
  })
  assert.equal(state.rows.value.length, 1)
  assert.equal(state.saved(), 0)
})
test('上游失败保留已选择模型与未保存显示名称', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => json({ error: '上游目录暂不可用' }, 502))
  const state = harness(context)
  await nextTick()
  state.rows.value = [{ ...row(), name: '我修改的名称' }]
  await state.discover()
  assert.equal(state.rows.value[0].name, '我修改的名称')
  assert.match(state.directoryError.value, /暂不可用/)
  assert.equal(state.loading.value, false)
})
test('模型保存失败后重试更新相同渠道编号，避免创建第二个渠道', async (context) => {
  const calls: { path: string; method?: string }[] = []
  let failModels = true
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    calls.push({ path: String(path), method: init?.method })
    if (String(path).endsWith('/models/'))
      return failModels ? json({ error: '稍后重试' }, 409) : json({ models: [] })
    return json({ id: 27 })
  })
  const state = harness(context)
  await nextTick()
  state.rows.value = [row()]
  state.modelsChanged.value = true
  await state.save()
  assert.equal(state.saved(), 0)
  failModels = false
  await state.save()
  assert.deepEqual(
    calls.map((call) => [call.path, call.method]),
    [
      ['/api/admin/channels/', 'POST'],
      ['/api/admin/channels/27/models/', 'PUT'],
      ['/api/admin/channels/27/', 'PUT'],
      ['/api/admin/channels/27/models/', 'PUT'],
    ],
  )
  assert.equal(state.saved(), 1)
})
test('地址改变后迟到的发现结果不覆盖当前草稿', async (context) => {
  let finish!: (response: Response) => void
  context.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Promise<Response>((resolve) => {
        finish = resolve
      }),
  )
  const state = harness(context)
  await nextTick()
  const pending = state.discover()
  state.draft.value.base_url = 'https://different.test/v1'
  await nextTick()
  finish(json({ models: [row('stale')], source: 'remote', notice: '' }))
  await pending
  assert.equal(state.rows.value.length, 0)
})

const limits: ProtocolCapabilities = {
  max_images: 10,
  reference: true,
  quality_options: ['low', 'medium', 'high', 'xhigh', 'max'],
  background_options: ['opaque', 'transparent'],
  max_references: 16,
  output_formats: ['png', 'webp', 'jpeg'],
  output_compression: true,
  complexity_options: ['low', 'medium', 'high'],
  moderation_options: ['auto', 'low'],
  input_fidelity: true,
  mask: true,
  markup: true,
  custom_size: true,
}

const advancedRow = (): CatalogModel => ({
  ...row(),
  name: '高级模型',
  sizes: ['1024x1024'],
  max_images: 4,
  max_references: 16,
  output_formats: ['png', 'webp'],
  supports_output_compression: true,
  complexity_options: ['low'],
  moderation_options: ['auto', 'low'],
  supports_input_fidelity: true,
  supports_mask: true,
  supports_markup: true,
  supports_custom_size: true,
})

test('模型高级能力配置只接受协议声明，并校验参考图与尺寸上限', () => {
  assert.equal(modelSettingsError(advancedRow(), limits), '')
  assert.match(modelSettingsError({ ...advancedRow(), max_references: 17 }, limits), /0 至 16/)
  assert.match(modelSettingsError({ ...advancedRow(), max_references: -1 }, limits), /0 至 16/)
  assert.match(
    modelSettingsError({ ...advancedRow(), output_formats: ['gif'] as never }, limits),
    /不支持/,
  )
  const gemini = {
    ...limits,
    output_compression: false,
    mask: false,
    markup: false,
    custom_size: false,
  }
  assert.match(
    modelSettingsError({ ...advancedRow(), supports_output_compression: true }, gemini),
    /不支持/,
  )
  assert.match(modelSettingsError({ ...advancedRow(), supports_mask: true }, gemini), /不支持/)
  assert.match(modelSettingsError({ ...advancedRow(), supports_markup: true }, gemini), /不支持/)
  assert.match(
    modelSettingsError({ ...advancedRow(), supports_custom_size: true }, gemini),
    /不支持/,
  )
  assert.equal(modelSettingsError({ ...advancedRow(), max_references: 0 }, limits), '')
})

test('高级能力配置随模型草稿一起保存，手动新增使用安全默认值', async (context) => {
  const requests: { path: string; body: { models?: CatalogModel[] } }[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    requests.push({ path: String(path), body: JSON.parse(String(init?.body)) })
    return json({ id: 27 })
  })
  const state = harness(context)
  await nextTick()
  state.manualId.value = 'gateway-model'
  state.addManual()
  const model = state.advancedModel.value!
  assert.deepEqual(model.output_formats, ['png'])
  assert.equal(model.max_references, 0)
  assert.equal(model.supports_mask, false)
  state.applyModel({
    ...model,
    name: '网关图像模型',
    output_formats: ['png', 'jpeg'],
    supports_output_compression: true,
    complexity_options: ['medium'],
    moderation_options: ['low'],
    supports_input_fidelity: true,
    supports_mask: true,
    supports_markup: true,
    supports_custom_size: true,
    max_references: 12,
  })
  state.setEnabled(state.rows.value[0], true)
  await state.save()
  const payload = requests[1].body.models?.[0]!
  assert.deepEqual(payload.output_formats, ['png', 'jpeg'])
  assert.equal(payload.supports_output_compression, true)
  assert.deepEqual(payload.complexity_options, ['medium'])
  assert.deepEqual(payload.moderation_options, ['low'])
  assert.equal(payload.supports_input_fidelity, true)
  assert.equal(payload.supports_mask, true)
  assert.equal(payload.supports_markup, true)
  assert.equal(payload.supports_custom_size, true)
  assert.equal(payload.max_references, 12)
})

test('高级配置先写入渠道草稿，保存时一起提交参考图选项', async (context) => {
  const requests: { path: string; body: { models?: CatalogModel[] } }[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    requests.push({ path: String(path), body: JSON.parse(String(init?.body)) })
    return json({ id: 27 })
  })
  const state = harness(context)
  await nextTick()
  state.manualId.value = 'image-custom'
  state.addManual()
  const model = state.advancedModel.value!
  assert.equal(model.supports_reference, false)
  state.applyModel({
    ...model,
    name: '我的图像模型',
    supports_reference: true,
    sizes: ['auto', '1024x1024'],
  })
  state.setEnabled(state.rows.value[0], true)
  assert.deepEqual(requests, [])
  assert.equal(state.advancedModel.value, null)
  await state.save()
  assert.equal(requests[1].path, '/api/admin/channels/27/models/')
  assert.equal(requests[1].body.models?.[0].name, '我的图像模型')
  assert.equal(requests[1].body.models?.[0].supports_reference, true)
  assert.deepEqual(requests[1].body.models?.[0].sizes, ['auto', '1024x1024'])
  assert.equal(requests[1].body.models?.[0].enabled, true)
})
