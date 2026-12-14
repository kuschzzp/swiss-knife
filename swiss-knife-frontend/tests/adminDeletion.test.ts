/** 后台确认删除回归：打开和取消不发请求，确认只发一次，错误保留可恢复状态。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { nextTick, ref } from 'vue'
import { useAdminDeletion } from '../src/features/admin/useAdminDeletion.ts'
import type { AdminEditorSelection } from '../src/features/admin/types.ts'

const channel = {
  id: 7,
  name: '待删除渠道',
  display_name: '',
  protocol: 'openai',
  base_url: 'https://gateway.test/v1',
  reference_field: 'image',
  priority: 0,
  enabled: true,
  has_api_key: true,
  capabilities: { max_images: 10, reference: true, quality_options: [], background_options: [] },
} as const

const channelSelection = (): AdminEditorSelection => ({
  section: 'channels',
  item: {
    ...channel,
    capabilities: { ...channel.capabilities, quality_options: [], background_options: [] },
  },
  removing: true,
})

function harness(context: import('node:test').TestContext) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: 'csrftoken=csrf-admin' },
  })
  context.after(() => {
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(console, 'warn', () => undefined)
  const selection = ref<AdminEditorSelection | null>(null)
  const canManage = ref(true)
  const messages: string[] = []
  const state = useAdminDeletion(
    selection,
    canManage,
    (message) => {
      messages.push(message)
      selection.value = null
    },
    (cause) => (cause instanceof Error ? cause.message : '删除失败'),
  )
  return { ...state, selection, canManage, messages }
}

test('打开渠道删除确认和取消不请求服务器，确认时才DELETE且等待期间防双击', async (context) => {
  let resolve!: (response: Response) => void
  const requests: { path: string; init?: RequestInit }[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    requests.push({ path: String(path), init })
    return new Promise<Response>((done) => {
      resolve = done
    })
  })
  const state = harness(context)
  state.selection.value = channelSelection()
  await nextTick()
  assert.equal(requests.length, 0)
  state.selection.value = null
  await state.confirmRemoval()
  assert.equal(requests.length, 0)
  state.selection.value = channelSelection()
  const pending = state.confirmRemoval()
  await state.confirmRemoval()
  assert.equal(requests.length, 1)
  assert.equal(requests[0].path, '/api/admin/channels/7/')
  assert.equal(requests[0].init?.method, 'DELETE')
  assert.equal(new Headers(requests[0].init?.headers).get('X-CSRFToken'), 'csrf-admin')
  assert.equal(state.deleting.value, true)
  resolve(new Response(null, { status: 204 }))
  await pending
  assert.deepEqual(state.messages, ['已删除渠道。'])
  assert.equal(state.selection.value, null)
})

test('删除失败保留确认和错误，重试成功只通知一次；编辑模式不得发送DELETE', async (context) => {
  let blocked = true
  context.mock.method(globalThis, 'fetch', async () =>
    blocked
      ? new Response(JSON.stringify({ error: '该渠道还有待处理任务。' }), {
          status: 409,
          headers: { 'Content-Type': 'application/json' },
        })
      : new Response(null, { status: 204 }),
  )
  const state = harness(context)
  state.selection.value = channelSelection()
  await state.confirmRemoval()
  assert.ok(state.selection.value)
  assert.match(state.deleteError.value, /待处理任务/)
  assert.deepEqual(state.messages, [])
  blocked = false
  await state.confirmRemoval()
  assert.deepEqual(state.messages, ['已删除渠道。'])
  state.selection.value = { section: 'channels', item: null }
  await state.confirmRemoval()
  assert.deepEqual(state.messages, ['已删除渠道。'])
})

test('确认请求结束前页面或身份失效时，不关闭新上下文或发成功通知', async (context) => {
  let resolve!: (response: Response) => void
  context.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Promise<Response>((done) => {
        resolve = done
      }),
  )
  const state = harness(context)
  state.selection.value = channelSelection()
  const pending = state.confirmRemoval()
  state.selection.value = null
  state.canManage.value = false
  resolve(new Response(null, { status: 204 }))
  await pending
  assert.deepEqual(state.messages, [])
})
