/** 针对本次职责拆分的回归：幂等重试、文件资源生命周期与账号异步边界。 */
import { test } from 'node:test'
import { ref } from 'vue'
import { useGenerationSubmission } from '../src/features/generation/useGenerationSubmission.ts'
import assert from 'node:assert/strict'
import { setImmediate } from 'node:timers/promises'
import { createSubmissionTracker } from '../src/features/generation/submission.ts'
import { createObjectUrlOwner } from '../src/shared/objectUrl.ts'
import { createStudio } from '../src/studio.ts'
import { ApiError } from '../src/shared/http.ts'
import type { Job, Model } from '../src/domain/types.ts'

const fields = {
  prompt: 'a tree',
  model: '1',
  size: '1024x1024',
  count: '1',
  quality: 'auto',
  background: 'auto',
}

test('网络重试复用幂等标识，参数、文件身份改变及确认完成后使用新标识', () => {
  let generated = 0
  const tracker = createSubmissionTracker<object | null>(() => String(++generated))
  assert.equal(tracker.requestIdFor(fields, null), '1')
  assert.equal(tracker.requestIdFor({ ...fields }, null), '1')
  assert.equal(tracker.requestIdFor({ ...fields, count: '2' }, null), '2')
  const reference = { name: 'same.png' }
  assert.equal(tracker.requestIdFor(fields, reference), '3')
  assert.equal(tracker.requestIdFor(fields, reference), '3')
  assert.equal(tracker.requestIdFor(fields, { name: 'same.png' }), '4')
  tracker.reset()
  assert.equal(tracker.requestIdFor(fields, null), '5')
})

test('替换或清空图片释放旧Blob地址，销毁过程可重复且不会再次释放', () => {
  const created: Blob[] = [],
    revoked: string[] = []
  const owner = createObjectUrlOwner(
    (blob) => {
      created.push(blob)
      return `blob:${created.length}`
    },
    (url) => revoked.push(url),
  )
  const a = new Blob(['one']),
    b = new Blob(['two'])
  assert.equal(owner.replace(a), 'blob:1')
  assert.equal(owner.replace(b), 'blob:2')
  assert.deepEqual(revoked, ['blob:1'])
  assert.equal(owner.replace(null), '')
  owner.dispose()
  owner.dispose()
  assert.deepEqual(revoked, ['blob:1', 'blob:2'])
  assert.equal(owner.replace(a), 'blob:3')
  owner.dispose()
  assert.deepEqual(revoked, ['blob:1', 'blob:2', 'blob:3'])
})

test('新预览创建失败后原地址仍已释放，不遗留隐藏文件引用', () => {
  let failed = false
  const revoked: string[] = []
  const owner = createObjectUrlOwner(
    () => {
      if (failed) throw Error('allocation failed')
      return 'blob:old'
    },
    (url) => revoked.push(url),
  )
  owner.replace(new Blob(['one']))
  failed = true
  assert.throws(() => owner.replace(new Blob(['two'])), /allocation failed/)
  owner.dispose()
  assert.deepEqual(revoked, ['blob:old'])
})

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => {
    resolve = done
  })
  return { promise, resolve }
}

const model = (id: number): Model => ({
  id,
  name: `model-${id}`,
  supports_reference: true,
  sizes: ['1024x1024'],
  max_images: 1,
  quality_options: [],
  background_options: [],
})
const job = (id: string): Job => ({
  id,
  prompt: 'test',
  model_name: 'model',
  size: '1024x1024',
  count: 1,
  status: 'succeeded',
  created_at: '2026-11-15T00:00:00Z',
  expires_at: null,
  error: null,
  images: [],
})
const json = (payload: unknown) =>
  new Response(JSON.stringify(payload), { headers: { 'Content-Type': 'application/json' } })

test('切换账号后，旧账号延迟返回的模型和任务不能写入新账号状态', async (context) => {
  const oldModels = deferred<Response>(),
    oldJobs = deferred<Response>()
  let account = 'alice'
  context.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, init?: RequestInit) => {
      const path = String(input)
      if (path.endsWith('/login/')) {
        account = JSON.parse(String(init?.body)).username
        return json({
          user: { username: account, is_superuser: false },
          quota: { limit: 50, remaining: 50 },
        })
      }
      if (path.endsWith('/models/'))
        return account === 'alice' ? oldModels.promise : json([model(2)])
      if (path.endsWith('/jobs/?page=1'))
        return account === 'alice'
          ? oldJobs.promise
          : json({ items: [job('bob-job')], next_page: null })
      throw Error(`unexpected request ${path}`)
    },
  )
  mockDocument(context)
  const studio = createStudio()
  const verification = { captcha_id: 'test-challenge', captcha_answer: 'Q7M4K' }
  await studio.authenticate('login', 'alice', 'password', verification)
  studio.draft.prompt = 'alice-private-draft'
  await studio.authenticate('login', 'bob', 'password', verification)
  await setImmediate()
  assert.equal(studio.session.value.user?.username, 'bob')
  assert.equal(studio.draft.prompt, '')
  oldModels.resolve(json([model(1)]))
  oldJobs.resolve(json({ items: [job('alice-job')], next_page: null }))
  await setImmediate()
  assert.deepEqual(
    studio.models.value.map((item) => item.id),
    [2],
  )
  assert.deepEqual(
    studio.jobs.value.map((item) => item.id),
    ['bob-job'],
  )
})

test('只有401清空全部私人状态，普通网络错误保留可重试草稿', () => {
  const studio = createStudio()
  studio.session.value = { user: { username: 'alice', is_superuser: false }, quota: null }
  studio.models.value = [model(1)]
  studio.jobs.value = [job('alice-job')]
  studio.draft.prompt = 'private'
  studio.appendReferences([
    {
      file: new File(['image'], 'private.png', { type: 'image/png' }),
      source: 'asset',
      assetId: 'private-asset',
    },
  ])
  studio.handleUnauthorized(new ApiError('offline', 0))
  assert.equal(studio.draft.prompt, 'private')
  studio.handleUnauthorized(new ApiError('expired', 401))
  assert.equal(studio.session.value.user, null)
  assert.deepEqual(studio.models.value, [])
  assert.deepEqual(studio.jobs.value, [])
  assert.equal(studio.draft.prompt, '')
  assert.equal(studio.draft.reference, null)
  assert.equal(studio.draft.referenceAssetId, null)
})

function mockDocument(context: import('node:test').TestContext) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: '', hidden: false },
  })
  context.after(() => {
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
}

test('兑换到账后旧会话读取不能覆盖新余额，并发刷新只采用最后发出的读取', async (context) => {
  mockDocument(context)
  const responses = [deferred<Response>(), deferred<Response>(), deferred<Response>()]
  let request = 0
  context.mock.method(globalThis, 'fetch', async () => responses[request++].promise)
  const studio = createStudio()
  const session = (credits: number) => ({
    user: { username: 'alice', is_superuser: false },
    quota: { limit: 50, remaining: 50 + credits, free_remaining: 50, credit_available: credits },
  })
  studio.session.value = session(0)
  const stale = studio.refreshSession()
  studio.applySession(session(100))
  responses[0].resolve(json(session(0)))
  await stale
  assert.equal(studio.session.value.quota?.credit_available, 100)
  const earlier = studio.refreshSession()
  const later = studio.refreshSession()
  responses[2].resolve(json(session(98)))
  await later
  responses[1].resolve(json(session(99)))
  await earlier
  assert.equal(studio.session.value.quota?.credit_available, 98)
  assert.equal(studio.session.value.quota?.remaining, 148)
})

function submissionHarness() {
  const studio = createStudio()
  studio.session.value = { user: { username: 'alice', is_superuser: true }, quota: null }
  studio.ready.value = true
  studio.models.value = [model(1)]
  studio.selectModel('1')
  studio.draft.prompt = 'a tree'
  studio.refreshSession = async () => undefined
  const navigated: unknown[] = []
  const router = {
    push: async (target: unknown) => {
      navigated.push(target)
    },
  } as unknown as import('vue-router').Router
  const route = { name: 'workspace' } as import('vue-router').RouteLocationNormalizedLoaded
  const error = ref('')
  const submission = useGenerationSubmission(studio, route, router, error, () => undefined)
  return { studio, error, submission, navigated }
}

test('实际提交路径保留网络重试幂等标识，成功后相同草稿再次提交使用新标识', async (context) => {
  mockDocument(context)
  const identifiers: string[] = []
  context.mock.method(globalThis, 'fetch', async (_input: unknown, init?: RequestInit) => {
    identifiers.push(String((init?.body as FormData).get('request_id')))
    if (identifiers.length === 1) throw Error('connection dropped')
    return json(job('created-job'))
  })
  const { studio, error, submission, navigated } = submissionHarness()
  await submission.submit()
  assert.match(error.value, /连接中断/)
  await submission.submit()
  assert.equal(studio.jobs.value[0].id, 'created-job')
  assert.equal(navigated.length, 1)
  await submission.submit()
  assert.equal(identifiers[0], identifiers[1])
  assert.notEqual(identifiers[1], identifiers[2])
  assert.equal(submission.busy.value, false)
})

test('明确409冲突后重置提交标识，后续重试不会一直落到同一个冲突请求', async (context) => {
  mockDocument(context)
  const identifiers: string[] = []
  context.mock.method(globalThis, 'fetch', async (_input: unknown, init?: RequestInit) => {
    identifiers.push(String((init?.body as FormData).get('request_id')))
    return identifiers.length === 1
      ? new Response(JSON.stringify({ error: 'conflict' }), { status: 409 })
      : json(job('created-job'))
  })
  const { submission } = submissionHarness()
  await submission.submit()
  await submission.submit()
  assert.notEqual(identifiers[0], identifiers[1])
})

test('提交等待期间切换账号，响应不进入新账号任务缓存且不触发跳转', async (context) => {
  mockDocument(context)
  const response = deferred<Response>()
  context.mock.method(globalThis, 'fetch', async () => response.promise)
  const { studio, submission, navigated } = submissionHarness()
  const pending = submission.submit()
  studio.session.value = { user: { username: 'bob', is_superuser: false }, quota: null }
  response.resolve(json(job('alice-created-job')))
  await pending
  assert.deepEqual(studio.jobs.value, [])
  assert.deepEqual(navigated, [])
  assert.equal(submission.busy.value, false)
})

test('建议使用参考图的案例可以只套用提示词，保留当前模型且提交纯文生图', async (context) => {
  mockDocument(context)
  const { studio, error, submission } = submissionHarness()
  studio.models.value = [{ ...model(1), supports_reference: false }, model(2)]
  studio.selectModel('1')
  studio.applyInspiration(
    {
      id: 'real-material',
      title: '真实素材',
      description: '',
      category: '人像',
      tags: [],
      prompt: '日落中的人物肖像',
      fields: [],
      requires_reference: true,
      cover_url: 'https://example.com/result.png',
      cover_kind: 'example',
      source_name: '测试',
      source_url: '',
      author: '',
      license: '',
      favorite: false,
    },
    {},
    'replace',
  )
  assert.equal(studio.draft.model, '1')
  assert.equal(studio.draft.templateRequiresReference, true)
  studio.draft.requiredReferenceCount = 2
  context.mock.method(globalThis, 'fetch', async (_input: unknown, init?: RequestInit) => {
    const data = init?.body as FormData
    assert.equal(data.get('prompt'), '日落中的人物肖像')
    assert.equal(data.get('model'), '1')
    assert.equal(data.getAll('references').length, 0)
    return json(job('prompt-only-job'))
  })
  await submission.submit()
  assert.equal(error.value, '')
  assert.equal(studio.jobs.value[0].id, 'prompt-only-job')
})
