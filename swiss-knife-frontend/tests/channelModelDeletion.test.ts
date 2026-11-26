/** 渠道模型删除请求与草稿回归：失败保留、等待互斥、保存不能重建未勾选候选。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { useChannelEditor } from '../src/features/admin/useChannelEditor.ts'
import type { AdminChannel, CatalogModel } from '../src/features/admin/types.ts'
import { clearToasts, toastMessages } from '../src/shared/toasts.ts'

const channel: AdminChannel = {
  id: 1,
  name: '测试渠道',
  protocol: 'openai',
  base_url: 'https://gateway.example/v1',
  reference_field: 'image',
  priority: 0,
  enabled: true,
  has_api_key: true,
  capabilities: {
    max_images: 10,
    reference: true,
    quality_options: ['low', 'medium', 'high'],
    background_options: ['opaque', 'transparent'],
  },
}
const row = (overrides: Partial<CatalogModel> = {}): CatalogModel => ({
  id: 5,
  upstream_model: 'image-test',
  name: '测试模型',
  sizes: ['auto'],
  max_images: 1,
  supports_reference: false,
  quality_options: [],
  background_options: [],
  enabled: true,
  is_default: false,
  configured: true,
  missing: false,
  image_candidate: true,
  ...overrides,
})
const json = (payload: unknown, status = 200) =>
  new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

function harness(context: import('node:test').TestContext) {
  clearToasts()
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: 'csrftoken=csrf-test' },
  })
  context.after(() => {
    clearToasts()
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(console, 'warn', () => undefined)
  let saved = 0
  let deleted = 0
  const state = useChannelEditor(
    channel,
    () => saved++,
    () => deleted++,
  )
  return { ...state, saved: () => saved, deleted: () => deleted }
}

test('删除模型配置使用DELETE与CSRF，等待期间禁止双击和保存，成功后同步配置列表', async (context) => {
  let resolve!: (value: Response) => void
  const requests: { path: string; init?: RequestInit }[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    requests.push({ path: String(path), init })
    return new Promise<Response>((done) => {
      resolve = done
    })
  })
  const state = harness(context)
  state.rows.value = [row()]
  const original = state.rows.value[0]
  state.confirmDelete(original)
  const pending = state.removeModel()
  await state.removeModel()
  await state.save()
  assert.equal(requests.length, 1)
  assert.equal(requests[0].path, '/api/admin/models/5/')
  assert.equal(requests[0].init?.method, 'DELETE')
  assert.equal(new Headers(requests[0].init?.headers).get('X-CSRFToken'), 'csrf-test')
  assert.equal(state.rows.value.length, 1)
  assert.equal(state.saving.value, true)
  resolve(new Response(null, { status: 204 }))
  await pending
  assert.deepEqual(state.rows.value, [])
  assert.equal(state.selectedDelete.value, null)
  assert.equal(state.deleted(), 1)
  assert.equal(state.saved(), 0)
  assert.deepEqual(
    toastMessages.value.map((message) => message.message),
    ['已删除模型配置。'],
  )
})

test('活动任务拒绝删除时保留原模型、确认框及未保存设置，并可重试', async (context) => {
  let blocked = true
  context.mock.method(globalThis, 'fetch', async () =>
    blocked ? json({ error: '该模型还有待处理任务。' }, 409) : new Response(null, { status: 204 }),
  )
  const state = harness(context)
  state.rows.value = [row()]
  state.rows.value[0].name = '尚未保存的新名称'
  state.confirmDelete(state.rows.value[0])
  await state.removeModel()
  assert.equal(state.rows.value[0].name, '尚未保存的新名称')
  assert.ok(state.selectedDelete.value)
  assert.match(state.deleteError.value, /待处理任务/)
  assert.equal(state.deleted(), 0)
  blocked = false
  await state.removeModel()
  assert.equal(state.rows.value.length, 0)
  assert.equal(state.deleted(), 1)
})

test('保存仅包含现有配置、启用候选和明确手动草稿，不将已删除或未勾选目录项建回', async (context) => {
  let body: { models: { upstream_model: string }[] } | undefined
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    if (String(path).endsWith('/models/') && init?.method === 'PUT')
      body = JSON.parse(String(init.body))
    if (String(path).endsWith('/channels/1/') && init?.method === 'PUT') return json(channel)
    return init?.method === 'DELETE' ? new Response(null, { status: 204 }) : json({ models: [] })
  })
  const state = harness(context)
  state.rows.value = [
    row(),
    row({ id: 6, upstream_model: 'saved-disabled', enabled: false }),
    row({ id: undefined, upstream_model: 'unselected-remote', configured: false, enabled: false }),
    row({ id: undefined, upstream_model: 'chosen-remote', configured: false }),
    row({
      id: undefined,
      upstream_model: 'manual-draft',
      configured: false,
      enabled: false,
      manual: true,
    }),
  ]
  state.confirmDelete(state.rows.value[0])
  await state.removeModel()
  state.modelsChanged.value = true
  await state.save()
  assert.deepEqual(
    body?.models.map((model) => model.upstream_model),
    ['saved-disabled', 'chosen-remote', 'manual-draft'],
  )
  assert.equal(state.saved(), 1)
})

test('移除未保存手动草稿不调用DELETE，也不改变其他模型的配置', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => assert.fail('本地草稿不应请求服务器'))
  const state = harness(context)
  state.rows.value = [
    row(),
    row({
      id: undefined,
      upstream_model: 'draft',
      configured: false,
      manual: true,
      enabled: false,
    }),
  ]
  state.confirmDelete(state.rows.value[1])
  await state.removeModel()
  assert.equal(state.rows.value.length, 1)
  assert.equal(state.rows.value[0].id, 5)
  assert.equal(state.deleted(), 0)
})

test('配置已被另一窗口删除或首个响应丢失时，404仍同步本地删除状态', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => json({ error: '记录不存在。' }, 404))
  const state = harness(context)
  state.rows.value = [row()]
  state.confirmDelete(state.rows.value[0])
  await state.removeModel()
  assert.deepEqual(state.rows.value, [])
  assert.equal(state.selectedDelete.value, null)
  assert.equal(state.deleteError.value, '')
  assert.equal(state.deleted(), 1)
})

test('已配置与上游目录分别筛选，全选只影响当前搜索结果', (context) => {
  const state = harness(context)
  state.rows.value = [
    row(),
    row({ upstream_model: 'saved-disabled', enabled: false }),
    row({ upstream_model: 'remote-one', name: '远程一', configured: false, enabled: false }),
    row({ upstream_model: 'remote-two', name: '远程二', configured: false, enabled: false }),
  ]
  assert.equal(state.shown.value.length, 2)
  state.tab.value = 'remote'
  state.query.value = 'remote-one'
  state.allShown.value = true
  assert.equal(state.rows.value[2].enabled, true)
  assert.equal(state.rows.value[3].enabled, false)
  assert.equal(state.rows.value[1].enabled, false)
})

test('重新拉取不会覆盖已经修改的模型草稿，上游失败仍保留配置', async (context) => {
  let failed = false
  context.mock.method(globalThis, 'fetch', async () =>
    failed
      ? json({ error: '上游错误' }, 502)
      : json({
          models: [
            row({ name: '上游名称' }),
            row({ upstream_model: 'new-remote', configured: false, enabled: false }),
          ],
          source: 'remote',
          notice: '',
        }),
  )
  const state = harness(context)
  state.rows.value = [row({ name: '我修改的名称' })]
  await state.discover()
  assert.equal(state.rows.value[0].name, '我修改的名称')
  assert.equal(state.rows.value.length, 2)
  failed = true
  await state.discover()
  assert.equal(state.rows.value[0].name, '我修改的名称')
  assert.equal(state.rows.value.length, 2)
  assert.match(state.directoryError.value, /上游错误/)
})
