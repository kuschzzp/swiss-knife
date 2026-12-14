/** 模型删除先进入编辑草稿：取消不落库，保存统一提交，重新发现不能撤销删除。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { useChannelEditor } from '../src/features/admin/useChannelEditor.ts'
import type { AdminChannel, CatalogModel } from '../src/features/admin/types.ts'
import { clearToasts, toastMessages } from '../src/shared/toasts.ts'

const channel: AdminChannel = {
  id: 1,
  name: '测试渠道',
  display_name: '',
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
  const state = useChannelEditor(channel, () => saved++)
  return { ...state, saved: () => saved }
}

test('删除已配置模型只改变草稿，放弃编辑后重新进入仍读取到原模型', async (context) => {
  const requests: string[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    assert.equal(init?.method, 'GET', '保存前不得发送配置写入或删除请求')
    requests.push(String(path))
    return json([{ ...row(), channel_id: channel.id }])
  })
  const state = harness(context)
  await state.loadConfigured()
  state.confirmDelete(state.rows.value[0])
  await state.removeModel()
  assert.equal(requests.length, 1)
  assert.deepEqual(state.rows.value, [])
  assert.equal(state.selectedDelete.value, null)
  assert.equal(state.modelsChanged.value, true)
  assert.equal(state.saved(), 0)
  assert.match(toastMessages.value[0].message, /保存渠道后生效/)
  const reopened = useChannelEditor(channel, () => undefined)
  await reopened.loadConfigured()
  assert.equal(reopened.rows.value[0].id, 5)
  assert.equal(requests.length, 2)
})

test('保存时才提交待删除清单，任务冲突保留编辑草稿并可重试', async (context) => {
  let blocked = true
  const batches: { deleted_model_ids: number[]; models: CatalogModel[] }[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    assert.equal(init?.method, 'PUT')
    if (String(path).endsWith('/channels/1/')) return json(channel)
    assert.equal(String(path), '/api/admin/channels/1/models/')
    assert.equal(new Headers(init?.headers).get('X-CSRFToken'), 'csrf-test')
    batches.push(JSON.parse(String(init?.body)))
    return blocked ? json({ error: '该模型还有待处理任务。' }, 409) : json({ models: [] })
  })
  const state = harness(context)
  state.rows.value = [row(), row({ id: 6, upstream_model: 'kept', name: '尚未保存的新名称' })]
  state.confirmDelete(state.rows.value[0])
  await state.removeModel()
  assert.equal(batches.length, 0)
  await state.save()
  assert.equal(state.rows.value[0].name, '尚未保存的新名称')
  assert.match(state.error.value, /待处理任务/)
  assert.deepEqual(batches[0].deleted_model_ids, [5])
  assert.equal(state.saved(), 0)
  blocked = false
  await state.save()
  assert.deepEqual(batches[1], batches[0])
  assert.equal(state.saved(), 1)
})

test('保存仅包含现有配置、启用候选和明确手动草稿，不将已删除或未勾选目录项建回', async (context) => {
  let body: { models: { upstream_model: string }[]; deleted_model_ids: number[] } | undefined
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    if (String(path).endsWith('/models/') && init?.method === 'PUT')
      body = JSON.parse(String(init.body))
    if (String(path).endsWith('/channels/1/') && init?.method === 'PUT') return json(channel)
    assert.notEqual(init?.method, 'DELETE')
    return json({ models: [] })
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
  await state.save()
  assert.deepEqual(
    body?.models.map((model) => model.upstream_model),
    ['saved-disabled', 'chosen-remote', 'manual-draft'],
  )
  assert.deepEqual(body?.deleted_model_ids, [5])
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
  assert.equal(state.modelsChanged.value, true)
})

test('重新拉取上游目录不会把当前草稿中待删除的模型加回来', async (context) => {
  context.mock.method(globalThis, 'fetch', async () =>
    json({ models: [row()], source: 'remote', notice: '' }),
  )
  const state = harness(context)
  state.rows.value = [row()]
  state.confirmDelete(state.rows.value[0])
  await state.removeModel()
  await state.discover()
  assert.deepEqual(state.rows.value, [])
  assert.equal(state.selectedDelete.value, null)
})

test('手动重新添加待删除模型会撤销删除，保留原编号和未保存能力', async (context) => {
  let body: { deleted_model_ids?: number[]; models: CatalogModel[] } | undefined
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    assert.equal(init?.method, 'PUT')
    if (String(path).endsWith('/models/')) body = JSON.parse(String(init?.body))
    return json(channel)
  })
  const state = harness(context)
  state.rows.value = [row({ name: '自定义名称', max_images: 3 })]
  state.confirmDelete(state.rows.value[0])
  await state.removeModel()
  state.manualId.value = 'image-test'
  state.addManual()
  assert.equal(state.rows.value[0].id, 5)
  assert.equal(state.rows.value[0].name, '自定义名称')
  assert.equal(state.rows.value[0].max_images, 3)
  state.advancedModel.value = null
  await state.save()
  assert.deepEqual(body?.deleted_model_ids ?? [], [])
  assert.equal(body?.models[0].name, '自定义名称')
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
