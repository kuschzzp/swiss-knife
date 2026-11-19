/** 控制台排障契约：请求编号可关联服务端，正常请求静默，敏感输入不能进入日志。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ApiError, api } from '../src/shared/http.ts'
import { diagnosticRequestId, reportUiFailure } from '../src/shared/diagnostics.ts'

const requestId = '71a598b2470c4c019768d55f40c6dfe5'

test('HTTP失败保留关联编号，日志不包含查询、表单、响应正文或Cookie', async (context) => {
  const warnings: unknown[][] = []
  context.mock.method(console, 'warn', (...args: unknown[]) => warnings.push(args))
  const previousDocument = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: 'csrftoken=private-csrf-value; sessionid=private-session-value' },
  })
  context.after(() => {
    if (previousDocument) Object.defineProperty(globalThis, 'document', previousDocument)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(globalThis, 'fetch', async (_input: unknown, init?: RequestInit) => {
    assert.equal(new Headers(init?.headers).get('X-CSRFToken'), 'private-csrf-value')
    assert.equal(JSON.parse(String(init?.body)).password, 'private-password-value')
    return Response.json(
      { error: 'private-response-value' },
      { status: 401, headers: { 'X-Request-ID': requestId } },
    )
  })

  await assert.rejects(
    api('login/?prompt=private-query-value#private-fragment-value', {
      username: 'private-account-value',
      password: 'private-password-value',
      prompt: 'private-prompt-value',
    }),
    (error: unknown) => {
      assert.ok(error instanceof ApiError)
      assert.equal(error.status, 401)
      assert.equal(error.requestId, requestId)
      assert.equal(error.message, 'private-response-value')
      return true
    },
  )
  assert.equal(warnings.length, 1)
  const fields = warnings[0]![1] as Record<string, unknown>
  assert.equal(fields.event, 'api.failed')
  assert.equal(fields.method, 'POST')
  assert.equal(fields.path, '/api/login/')
  assert.equal(fields.status, 401)
  assert.equal(fields.request_id, requestId)
  assert.equal(fields.reason, 'http')
  assert.ok(Number(fields.duration_ms) >= 0)
  assert.doesNotMatch(JSON.stringify(warnings), /private-/)
})

test('成功请求不写控制台，既有ApiError双参数构造仍然可用', async (context) => {
  const warnings: unknown[][] = []
  context.mock.method(console, 'warn', (...args: unknown[]) => warnings.push(args))
  context.mock.method(globalThis, 'fetch', async () => Response.json({ available: true }))
  assert.deepEqual(await api('models/'), { available: true })
  assert.equal(warnings.length, 0)
  const error = new ApiError('原有调用', 409)
  assert.equal(error.status, 409)
  assert.equal(error.requestId, undefined)
})

test('连接失败只记录状态0与安全路径，不输出底层网络异常', async (context) => {
  const warnings: unknown[][] = []
  context.mock.method(console, 'warn', (...args: unknown[]) => warnings.push(args))
  context.mock.method(globalThis, 'fetch', async () => {
    throw new Error('private-network-response https://private-host/?token=private-token-value')
  })
  await assert.rejects(api('jobs/?q=private-search-value'), (error: unknown) => {
    assert.ok(error instanceof ApiError)
    assert.equal(error.status, 0)
    assert.equal(error.requestId, undefined)
    return true
  })
  assert.equal(warnings.length, 1)
  const fields = warnings[0]![1] as Record<string, unknown>
  assert.equal(fields.path, '/api/jobs/')
  assert.equal(fields.reason, 'network')
  assert.equal(fields.request_id, null)
  assert.doesNotMatch(JSON.stringify(warnings), /private-/)
})

test('响应解码失败仍保留服务端编号，不能把原始响应作为日志', async (context) => {
  const warnings: unknown[][] = []
  context.mock.method(console, 'warn', (...args: unknown[]) => warnings.push(args))
  context.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Response('private-invalid-json-value', {
        headers: { 'Content-Type': 'application/json', 'X-Request-ID': requestId },
      }),
  )
  await assert.rejects(api('models/'), (error: unknown) => {
    assert.ok(error instanceof ApiError)
    assert.equal(error.status, 200)
    assert.equal(error.requestId, requestId)
    assert.equal(error.message, '服务返回的数据无法读取，请稍后重试。')
    return true
  })
  assert.equal(warnings.length, 1)
  assert.equal((warnings[0]![1] as Record<string, unknown>).reason, 'invalid_json')
  assert.doesNotMatch(JSON.stringify(warnings), /private-/)
})

test('图片类型错误只记录类型校验失败，不输出图片或响应头', async (context) => {
  const warnings: unknown[][] = []
  context.mock.method(console, 'warn', (...args: unknown[]) => warnings.push(args))
  context.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Response('private-image-value', {
        headers: {
          'Content-Type': 'image/jpeg',
          'X-Request-ID': requestId,
          'X-Private-Token': 'private-header-value',
        },
      }),
  )
  await assert.rejects(api('tools/cutout/', undefined, 'blob'), (error: unknown) => {
    assert.ok(error instanceof ApiError)
    assert.equal(error.requestId, requestId)
    return true
  })
  assert.equal(warnings.length, 1)
  assert.equal((warnings[0]![1] as Record<string, unknown>).reason, 'invalid_content_type')
  assert.doesNotMatch(JSON.stringify(warnings), /private-/)
})

test('Vue异常保留调用位置，移除多行消息、URL查询和原始异常对象', () => {
  const records: unknown[][] = []
  const sink = { warn: () => {}, error: (...args: unknown[]) => records.push(args) }
  const error = new TypeError('private-password-value\nprivate-prompt-value')
  error.stack =
    `TypeError: ${error.message}\n` +
    '    at render (https://private-host/src/Component.vue?token=private-query-value:21:7)\n' +
    '    at update (https://private-host/runtime-core.js:44:9)'
  reportUiFailure(error, 'render function', sink)
  assert.equal(records.length, 1)
  const fields = records[0]![1] as Record<string, unknown>
  assert.equal(fields.error_type, 'TypeError')
  assert.equal(fields.phase, 'render function')
  assert.deepEqual(fields.frames, ['Component.vue:21:7', 'runtime-core.js:44:9'])
  assert.doesNotMatch(JSON.stringify(records), /private-/)
  assert.equal(Object.values(fields).includes(error), false)
})

test('未知异常与不可信请求编号不得直接写入控制台', () => {
  const records: unknown[][] = []
  const sink = { warn: () => {}, error: (...args: unknown[]) => records.push(args) }
  reportUiFailure({ password: 'private-password-value' }, 'private-phase-value', sink)
  const fields = records[0]![1] as Record<string, unknown>
  assert.equal(fields.error_type, 'NonError')
  assert.equal(fields.phase, 'unknown')
  assert.deepEqual(fields.frames, [])
  assert.equal(diagnosticRequestId('private-request-header-value'), undefined)
  assert.equal(diagnosticRequestId(requestId), requestId)
  assert.doesNotMatch(JSON.stringify(records), /private-/)
})
