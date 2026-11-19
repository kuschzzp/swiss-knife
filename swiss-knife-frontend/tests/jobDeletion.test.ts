/** 删除实际 HTTP 与并发回归：只有成功才移除，迟到轮询不得复活已删除任务。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { nextTick, reactive, ref } from 'vue'
import type { RouteLocationNormalizedLoaded } from 'vue-router'
import { createStudio } from '../src/studio.ts'
import { useJobDeletion } from '../src/features/generation/useJobDeletion.ts'
import { useJobs } from '../src/features/generation/useJobs.ts'
import { useJobDetail } from '../src/features/generation/useJobDetail.ts'
import type { Job, Session } from '../src/domain/types.ts'
import { clearToasts, toastMessages } from '../src/shared/toasts.ts'

const record: Job = {
  id: 'private-job',
  prompt: '待删除记录',
  model_name: '测试模型',
  size: 'auto',
  count: 1,
  status: 'succeeded',
  created_at: '2026-11-19T00:00:00Z',
  expires_at: null,
  error: null,
  images: [
    {
      id: 'private-image',
      url: '/api/images/private-image/',
      download_url: '/api/images/private-image/?download=1',
    },
  ],
}
const json = (payload: unknown, status = 200) =>
  new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

function harness(context: import('node:test').TestContext) {
  clearToasts()
  context.after(clearToasts)
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: 'csrftoken=test-csrf', hidden: false },
  })
  context.after(() => {
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(console, 'warn', () => undefined)
  const studio = createStudio()
  studio.session.value = { user: { username: 'alice', is_superuser: false }, quota: null }
  studio.ready.value = true
  studio.upsertJob(record)
  let refreshed = 0
  studio.refreshSession = async () => {
    refreshed++
  }
  const removed: string[] = []
  const deletion = useJobDeletion(studio, (job) => {
    removed.push(job.id)
  })
  return { studio, removed, ...deletion, refreshed: () => refreshed }
}

test('确认删除使用DELETE和CSRF，成功前保留记录，等待期间防止双击', async (context) => {
  let resolve!: (response: Response) => void
  const response = new Promise<Response>((done) => {
    resolve = done
  })
  const requests: { path: string; init?: RequestInit }[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown, init?: RequestInit) => {
    requests.push({ path: String(path), init })
    return response
  })
  const state = harness(context)
  state.confirmDelete(record)
  const pending = state.remove()
  await state.remove()
  assert.equal(requests.length, 1)
  assert.equal(requests[0].path, '/api/jobs/private-job/')
  assert.equal(requests[0].init?.method, 'DELETE')
  assert.equal(new Headers(requests[0].init?.headers).get('X-CSRFToken'), 'test-csrf')
  assert.equal(requests[0].init?.body, undefined)
  assert.equal(state.studio.jobs.value.length, 1)
  assert.equal(state.deleting.value, true)
  resolve(new Response(null, { status: 204 }))
  await pending
  assert.deepEqual(state.studio.jobs.value, [])
  assert.deepEqual(state.removed, ['private-job'])
  assert.equal(state.selectedDelete.value, null)
  assert.match(toastMessages.value[0]?.message || '', /对应图片/)
  assert.equal(state.refreshed(), 1)
})

test('文件删除失败保留记录并允许重试，404则按已删除同步缓存', async (context) => {
  let missing = false
  context.mock.method(globalThis, 'fetch', async () =>
    json({ error: missing ? '记录不存在。' : '图片删除失败。' }, missing ? 404 : 503),
  )
  const state = harness(context)
  state.confirmDelete(record)
  await state.remove()
  assert.equal(state.studio.jobs.value.length, 1)
  assert.equal(state.selectedDelete.value?.id, record.id)
  assert.match(state.deleteError.value, /图片删除失败/)
  missing = true
  await state.remove()
  assert.deepEqual(state.studio.jobs.value, [])
  assert.deepEqual(state.removed, ['private-job'])
})

test('删除响应晚于账号切换时不清新账号缓存，不执行旧页删除回调', async (context) => {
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
  state.confirmDelete(record)
  const pending = state.remove()
  state.studio.session.value = { user: { username: 'bob', is_superuser: false }, quota: null }
  await nextTick()
  resolve(new Response(null, { status: 204 }))
  await pending
  assert.equal(state.studio.jobs.value.length, 1)
  assert.deepEqual(state.removed, [])
  assert.equal(state.selectedDelete.value, null)
  assert.equal(toastMessages.value.length, 0)
})

test('进行中的任务不能在前端开启删除确认', (context) => {
  const state = harness(context)
  state.confirmDelete({ ...record, status: 'running' })
  assert.equal(state.selectedDelete.value, null)
})

test('删除后迟到的轮询响应不能重新插入任务，账号版本变化后删除标记不串号', async (context) => {
  harness(context)
  let version = 1
  const session = ref<Session>({ user: { username: 'alice', is_superuser: false }, quota: null })
  const cache = useJobs(
    session,
    () => version,
    () => false,
    async () => undefined,
  )
  cache.upsertJob({ ...record, status: 'running' })
  let resolve!: (response: Response) => void
  context.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Promise<Response>((done) => {
        resolve = done
      }),
  )
  const pending = cache.pollJobs()
  cache.removeJob(record.id)
  resolve(json(record))
  await pending
  cache.upsertJob(record)
  assert.deepEqual(cache.jobs.value, [])
  assert.equal(cache.isJobDeleted(record.id), true)
  version++
  cache.upsertJob(record)
  assert.equal(cache.jobs.value.length, 1)
  assert.equal(cache.isJobDeleted(record.id), false)
})

test('当前详情被删除后清空预览，未结束的详情请求也不能复活记录', async (context) => {
  const state = harness(context)
  state.studio.jobs.value = []
  let resolve!: (response: Response) => void
  context.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Promise<Response>((done) => {
        resolve = done
      }),
  )
  const route = reactive({ params: { id: record.id } }) as unknown as RouteLocationNormalizedLoaded
  const detail = useJobDetail(state.studio, route)
  detail.preview.value = record.images[0]
  state.studio.removeJob(record.id)
  await nextTick()
  resolve(json(record))
  await setImmediate()
  assert.equal(detail.preview.value, null)
  assert.match(detail.detailError.value, /已删除/)
  assert.deepEqual(state.studio.jobs.value, [])
})
