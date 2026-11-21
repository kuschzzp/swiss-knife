/** 工具草稿跨认证路由恢复，以及换号、退出和失效时的真实 Studio 清理边界。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { TestContext } from 'node:test'
import { effectScope } from 'vue'
import { createToolDrafts } from '../src/features/tools/toolDrafts.ts'
import { createStudio } from '../src/studio.ts'
import { ApiError } from '../src/api.ts'
import type { Session } from '../src/api.ts'

const png = () => new File(['source'], 'original.png', { type: 'image/png' })
const account = (username: string): Session => ({
  user: { username, is_superuser: false },
  quota: null,
})
const verification = { captcha_id: 'challenge', captcha_answer: 'ABCDE' }

function harness(context: TestContext, next: Session = account('alice')) {
  const previousDocument = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', { configurable: true, value: { cookie: '' } })
  const scope = effectScope()
  const studio = scope.run(createStudio)!
  context.mock.method(globalThis, 'fetch', async (path: unknown) => {
    const url = String(path)
    const value = url.includes('/models/') ? [] : url.includes('/jobs/') ? { items: [] } : next
    return new Response(JSON.stringify(value), {
      headers: { 'Content-Type': 'application/json' },
    })
  })
  context.after(() => {
    scope.stop()
    if (previousDocument) Object.defineProperty(globalThis, 'document', previousDocument)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  return studio
}

test('各工具和Studio实例分别保留原图，清理会同步更新仍被页面持有的草稿', () => {
  const drafts = createToolDrafts()
  const upscale = drafts.forOperation('upscale')
  const file = png()
  upscale.original = file
  upscale.scale = 4
  assert.equal(drafts.forOperation('upscale').original, file)
  assert.equal(drafts.forOperation('remove-background').original, null)
  assert.equal(createToolDrafts().forOperation('upscale').original, null)
  assert.deepEqual(Object.keys(upscale).sort(), ['original', 'scale'])
  drafts.clear()
  assert.equal(upscale.original, null)
  assert.equal(upscale.scale, 2)
})

test('游客首次登录后重新打开工具可恢复同一File和倍率，不必重新上传', async (context) => {
  const studio = harness(context)
  const file = png()
  const draft = studio.toolDrafts.forOperation('upscale')
  draft.original = file
  draft.scale = 4
  assert.equal(studio.requireAccount(), false)
  assert.equal(studio.authMode.value, 'login')
  await studio.authenticate('login', 'alice', 'password', verification)
  const restored = studio.toolDrafts.forOperation('upscale')
  assert.equal(restored.original, file)
  assert.equal(restored.scale, 4)
  assert.equal(studio.authMode.value, null)
})

test('真实账号切换清空所有工具原图和倍率，不把上一账号文件带给新账号', async (context) => {
  const studio = harness(context, account('bob'))
  studio.session.value = account('alice')
  const upscale = studio.toolDrafts.forOperation('upscale')
  const enhance = studio.toolDrafts.forOperation('enhance')
  upscale.original = png()
  upscale.scale = 4
  enhance.original = png()
  await studio.authenticate('login', 'bob', 'password', verification)
  assert.equal(upscale.original, null)
  assert.equal(upscale.scale, 2)
  assert.equal(enhance.original, null)
})

test('会话刷新发现外部换号和主动退出均清空挂载页面的工具草稿', async (context) => {
  const studio = harness(context, account('bob'))
  studio.session.value = account('alice')
  const draft = studio.toolDrafts.forOperation('remove-background')
  draft.original = png()
  await studio.refreshSession()
  assert.equal(draft.original, null)
  draft.original = png()
  await studio.signOut()
  assert.equal(draft.original, null)
  assert.equal(studio.session.value.user, null)
})

test('401会话失效清空工具原图，普通错误保留可重试的草稿', (context) => {
  const studio = harness(context)
  studio.session.value = account('alice')
  const draft = studio.toolDrafts.forOperation('upscale')
  const file = png()
  draft.original = file
  draft.scale = 4
  studio.handleUnauthorized(new Error('offline'))
  assert.equal(draft.original, file)
  studio.handleUnauthorized(new ApiError('登录已失效', 401))
  assert.equal(draft.original, null)
  assert.equal(draft.scale, 2)
  assert.equal(studio.authMode.value, 'login')
})
