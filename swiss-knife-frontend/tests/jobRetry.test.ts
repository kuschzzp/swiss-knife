/** 一键重试的实际请求回归：原任务接口、幂等编号、防双击和账号异步边界。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ref } from 'vue'
import type { Router } from 'vue-router'
import { createStudio } from '../src/studio.ts'
import { useJobRetry } from '../src/features/generation/useJobRetry.ts'
import type { Job } from '../src/domain/types.ts'

const failed: Job = {
  id: 'failed-job',
  prompt: '原提示词',
  model_name: '原模型',
  size: 'auto',
  count: 1,
  status: 'failed',
  created_at: '2026-11-19T00:00:00Z',
  expires_at: null,
  error: '生成超时，请重新生成。',
  images: [],
}
const created: Job = { ...failed, id: 'new-job', status: 'queued', error: null }
const json = (payload: unknown, status = 200) =>
  new Response(JSON.stringify(payload), { status, headers: { 'Content-Type': 'application/json' } })

function harness(context: import('node:test').TestContext) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', { configurable: true, value: { cookie: '' } })
  context.after(() => {
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(console, 'warn', () => undefined)
  const studio = createStudio()
  studio.session.value = { user: { username: 'alice', is_superuser: false }, quota: null }
  studio.ready.value = true
  const navigated: unknown[] = [],
    restored: string[] = []
  let refreshed = 0
  studio.refreshSession = async () => {
    refreshed++
  }
  const router = {
    push: async (value: unknown) => {
      navigated.push(value)
    },
  } as unknown as Router
  const busy = ref(false),
    error = ref('')
  const { retry } = useJobRetry(studio, router, busy, error, async (job) => {
    restored.push(job.id)
  })
  return { studio, navigated, restored, busy, error, retry, refreshed: () => refreshed }
}

test('点击重新生成直接提交原任务重试接口，等待期间双击不会重复发出请求', async (context) => {
  let resolve!: (value: Response) => void
  const response = new Promise<Response>((done) => {
    resolve = done
  })
  const calls: string[] = []
  context.mock.method(globalThis, 'fetch', async (path: unknown) => {
    calls.push(String(path))
    return response
  })
  const state = harness(context)
  const first = state.retry(failed)
  const second = state.retry(failed)
  assert.equal(state.busy.value, true)
  assert.deepEqual(calls, ['/api/jobs/failed-job/retry/'])
  resolve(json(created))
  await Promise.all([first, second])
  assert.equal(state.studio.jobs.value[0]?.id, 'new-job')
  assert.deepEqual(state.navigated, [{ name: 'workspace', params: { id: 'new-job' } }])
  assert.equal(state.refreshed(), 1)
  assert.equal(state.busy.value, false)
})

test('响应丢失时再次点击复用幂等编号，成功后才允许下一次新的重试', async (context) => {
  const identifiers: string[] = []
  context.mock.method(globalThis, 'fetch', async (_path: unknown, init?: RequestInit) => {
    identifiers.push(String((init?.body as FormData).get('request_id')))
    if (identifiers.length === 1) throw Error('offline')
    return json(created)
  })
  const state = harness(context)
  await state.retry(failed)
  assert.match(state.error.value, /连接中断/)
  await state.retry(failed)
  await state.retry(failed)
  assert.equal(identifiers[0], identifiers[1])
  assert.notEqual(identifiers[1], identifiers[2])
})

test('切换账号后旧重试响应不能插入新账号任务或改变路由', async (context) => {
  let resolve!: (value: Response) => void
  const response = new Promise<Response>((done) => {
    resolve = done
  })
  context.mock.method(globalThis, 'fetch', async () => response)
  const state = harness(context)
  const pending = state.retry(failed)
  state.studio.session.value = { user: { username: 'bob', is_superuser: false }, quota: null }
  resolve(json(created))
  await pending
  assert.deepEqual(state.studio.jobs.value, [])
  assert.deepEqual(state.navigated, [])
})

test('旧参考图确已丢失时才退回编辑，普通冲突不偷偷改草稿或模型', async (context) => {
  let missing = true
  context.mock.method(globalThis, 'fetch', async () =>
    json({ error: missing ? '参考图已不可用，请重新上传。' : '任务当前状态不能重试。' }, 409),
  )
  const state = harness(context)
  await state.retry({ ...failed, has_reference: true, reference_count: 2 })
  assert.deepEqual(state.restored, ['failed-job'])
  assert.match(state.error.value, /参考图/)
  missing = false
  await state.retry({ ...failed, has_reference: true })
  assert.deepEqual(state.restored, ['failed-job'])
  assert.match(state.error.value, /状态/)
})
