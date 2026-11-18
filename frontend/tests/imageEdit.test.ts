/** 原图编辑的异步边界、草稿保护，以及真实 multipart 提交契约。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { TestContext } from 'node:test'
import { effectScope, ref } from 'vue'
import { createStudio } from '../src/studio.ts'
import { loadEditImage, useImageEdit } from '../src/features/generation/useImageEdit.ts'
import { useGenerationSubmission } from '../src/features/generation/useGenerationSubmission.ts'
import type { JobImage, Model } from '../src/domain/types.ts'

const image: JobImage = { id: 'result-1', url: 'https://external.invalid/image', download_url: '' }
const png = () => new Response(new Blob(['source'], { type: 'image/png' }))
const model: Model = {
  id: 1,
  name: 'editable',
  supports_reference: true,
  max_references: 8,
  sizes: ['1024x1024'],
  max_images: 2,
  quality_options: [],
  background_options: [],
}

function harness(context: TestContext) {
  const scope = effectScope()
  const studio = scope.run(() => createStudio())!
  studio.session.value = { user: { username: 'alice', is_superuser: true }, quota: null }
  studio.models.value = [model]
  studio.selectModel('1')
  studio.ready.value = true
  const error = ref('')
  let applied = 0
  const edit = scope.run(() =>
    useImageEdit(studio, error, () => {
      applied++
    }),
  )!
  context.after(() => scope.stop())
  return { studio, error, edit, scope, applied: () => applied }
}

function deferred() {
  let resolve!: (value: Response) => void
  const promise = new Promise<Response>((done) => {
    resolve = done
  })
  return { promise, resolve }
}

test('现有提示词须确认；取消保留草稿，已有参考图与编辑原图并存', async (context) => {
  const { studio, edit } = harness(context)
  const fetch = context.mock.method(globalThis, 'fetch', async () => png())
  studio.draft.prompt = '保留我的草稿'
  await edit.editImage(image)
  assert.equal(edit.pendingEdit.value?.id, image.id)
  assert.equal(fetch.mock.callCount(), 0)
  edit.cancelEditSelection()
  assert.equal(studio.draft.prompt, '保留我的草稿')
  studio.draft.prompt = ''
  studio.appendReferences([
    { file: new File(['old'], 'old.png', { type: 'image/png' }), source: 'upload' },
  ])
  await edit.editImage(image)
  assert.equal(fetch.mock.callCount(), 1)
  assert.equal(studio.draft.reference.name, 'old.png')
  assert.equal(studio.draft.references[1]?.source, 'edit')
})

test('确认后按本站图片标识读取原图，解除素材模板来源，不自动提交生图', async (context) => {
  const { studio, edit, applied } = harness(context)
  studio.draft.prompt = 'old'
  studio.draft.libraryItemId = 'old-template'
  studio.draft.templateValues = { key: 'old' }
  const requests: string[] = []
  context.mock.method(globalThis, 'fetch', async (input: unknown, init?: RequestInit) => {
    requests.push(String(input))
    assert.equal(init?.credentials, 'same-origin')
    assert.equal(init?.body, undefined)
    return png()
  })
  await edit.editImage(image, true)
  assert.deepEqual(requests, ['/api/images/result-1/'])
  assert.equal(studio.draft.reference?.type, 'image/png')
  assert.equal(await studio.draft.reference?.text(), 'source')
  assert.equal(studio.draft.prompt, '')
  assert.equal(studio.draft.referenceAssetId, null)
  assert.equal(studio.draft.libraryItemId, null)
  assert.deepEqual(studio.draft.templateValues, {})
  assert.equal(edit.editing.value, true)
  assert.equal(applied(), 1)
})

test('当前模型不支持参考图时切换到支持的模型，并归一化参数', async (context) => {
  const { studio, edit } = harness(context)
  studio.models.value = [{ ...model, id: 2, supports_reference: false, sizes: ['512x512'] }, model]
  studio.selectModel('2')
  context.mock.method(globalThis, 'fetch', async () => png())
  await edit.editImage(image)
  assert.equal(studio.draft.model, '1')
  assert.equal(studio.draft.size, '1024x1024')
  assert.equal(studio.draft.reference?.type, 'image/png')
})

test('读取中更改草稿即使又改回原值，也不会被旧请求覆盖', async (context) => {
  const { studio, edit, error, applied } = harness(context)
  const response = deferred()
  context.mock.method(globalThis, 'fetch', async () => response.promise)
  const pending = edit.editImage(image)
  studio.draft.prompt = '新草稿'
  studio.draft.prompt = ''
  response.resolve(png())
  await pending
  assert.equal(studio.draft.reference, null)
  assert.equal(applied(), 0)
  assert.match(error.value, /草稿已更新/)
})

test('读取期间取消、卸载、切换账号均使旧响应失效', async (context) => {
  for (const change of ['cancel', 'unmount', 'account']) {
    const { studio, edit, scope, applied } = harness(context)
    const response = deferred()
    const mock = context.mock.method(globalThis, 'fetch', async () => response.promise)
    const pending = edit.editImage(image)
    if (change === 'cancel') edit.cancelEditSelection()
    if (change === 'unmount') scope.stop()
    if (change === 'account') {
      studio.session.value = { user: { username: 'bob', is_superuser: true }, quota: null }
      studio.draft.prompt = 'bob的草稿'
    }
    response.resolve(png())
    await pending
    assert.equal(studio.draft.reference, null)
    assert.equal(applied(), 0)
    if (change === 'account') assert.equal(studio.draft.prompt, 'bob的草稿')
    mock.mock.restore()
  }
})

test('401清空私人状态并要求重新登录；404和网络错误保留原草稿供重试', async (context) => {
  for (const status of [401, 404, 0]) {
    const { studio, edit, error } = harness(context)
    studio.draft.prompt = '原草稿'
    const mock = context.mock.method(globalThis, 'fetch', async () => {
      if (!status) throw Error('offline')
      return new Response('', { status })
    })
    await edit.editImage(image, true)
    if (status === 401) {
      assert.equal(studio.session.value.user, null)
      assert.equal(studio.draft.prompt, '')
      assert.equal(studio.authMode.value, 'login')
    } else {
      assert.equal(studio.draft.prompt, '原草稿')
      assert.equal(studio.draft.reference, null)
      assert.ok(error.value)
    }
    assert.equal(edit.editBusy.value, false)
    mock.mock.restore()
  }
})

test('旧账号的延迟401不会注销新账号', async (context) => {
  const { studio, edit } = harness(context)
  const response = deferred()
  context.mock.method(globalThis, 'fetch', async () => response.promise)
  const pending = edit.editImage(image)
  studio.session.value = { user: { username: 'bob', is_superuser: false }, quota: null }
  studio.draft.prompt = 'bob'
  response.resolve(new Response('', { status: 401 }))
  await pending
  assert.equal(studio.session.value.user?.username, 'bob')
  assert.equal(studio.draft.prompt, 'bob')
})

test('非图片、空文件与超过10MB的图片均不能用作编辑原图', async (context) => {
  for (const blob of [
    new Blob(['html'], { type: 'text/html' }),
    new Blob([], { type: 'image/png' }),
    new Blob([new Uint8Array(10 * 1024 * 1024 + 1)], { type: 'image/png' }),
  ]) {
    const mock = context.mock.method(globalThis, 'fetch', async () => new Response(blob))
    await assert.rejects(loadEditImage(image), /10 MB/)
    mock.mock.restore()
  }
})

test('追加参考图保留编辑态，移除原图或退出编辑只解除对应原图', async (context) => {
  const { studio, edit } = harness(context)
  context.mock.method(globalThis, 'fetch', async () => png())
  await edit.editImage(image)
  const original = studio.draft.editSource!.referenceId
  studio.appendReferences([
    { file: new File(['new'], 'new.png', { type: 'image/png' }), source: 'upload' },
  ])
  assert.equal(edit.editing.value, true)
  studio.removeReference(original)
  assert.equal(edit.editing.value, false)
  assert.equal(studio.draft.templateRequiresReference, false)
  await edit.editImage(image, true)
  studio.draft.prompt = '修改背景'
  edit.leaveImageEdit()
  assert.equal(studio.draft.reference?.name, 'new.png')
  assert.equal(studio.draft.references.length, 1)
  assert.equal(studio.draft.prompt, '修改背景')
  assert.equal(edit.editing.value, false)
})

test('编辑草稿需用户填写修改要求并主动提交，提交带原图multipart字段', async (context) => {
  const { studio, edit } = harness(context)
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', { configurable: true, value: { cookie: '' } })
  context.after(() => {
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  let submitted = 0
  context.mock.method(globalThis, 'fetch', async (input: unknown, init?: RequestInit) => {
    if (String(input).startsWith('/api/images/')) return png()
    submitted++
    const body = init?.body as FormData
    assert.equal(body.get('prompt'), '将背景改成海边')
    assert.equal(await (body.get('references') as File).text(), 'source')
    assert.equal(body.get('reference'), null)
    return new Response(
      JSON.stringify({ id: 'edited-job', created_at: '2026-11-16', images: [] }),
      { headers: { 'Content-Type': 'application/json' } },
    )
  })
  await edit.editImage(image)
  assert.equal(submitted, 0)
  studio.refreshSession = async () => undefined
  const error = ref('')
  const submission = useGenerationSubmission(
    studio,
    { name: 'workspace' } as never,
    { push: async () => undefined } as never,
    error,
    () => undefined,
  )
  await submission.submit()
  assert.match(error.value, /提示词/)
  assert.equal(submitted, 0)
  studio.draft.prompt = '将背景改成海边'
  await submission.submit()
  assert.equal(submitted, 1)
  assert.equal(studio.jobs.value[0]?.id, 'edited-job')
})
