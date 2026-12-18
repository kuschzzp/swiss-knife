/** 批量上传的部分失败、容量变化与卸载回收，直接驱动实际素材用例。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createRenderer } from 'vue'
import { useAssets } from '../src/features/library/useAssets.ts'
import { libraryService } from '../src/features/library/service.ts'
import type { LibraryAsset } from '../src/features/library/types.ts'

function harness(context: import('node:test').TestContext, maxCount = 100) {
  context.mock.method(libraryService, 'assets', async () => ({
    items: [],
    usage: { count: 0, max_count: maxCount, bytes: 0, max_bytes: 100000 },
  }))
  const revoked: string[] = []
  context.mock.method(URL, 'createObjectURL', () => `blob:${crypto.randomUUID()}`)
  context.mock.method(URL, 'revokeObjectURL', (url: string) => revoked.push(url))
  const renderer = createRenderer<object, object>({
    patchProp() {},
    insert() {},
    remove() {},
    createElement: () => ({}),
    createText: () => ({}),
    createComment: () => ({}),
    setText() {},
    setElementText() {},
    parentNode: () => null,
    nextSibling: () => null,
  })
  let state!: ReturnType<typeof useAssets>
  const failures: unknown[] = []
  const app = renderer.createApp({
    setup() {
      state = useAssets((error) => failures.push(error))
      return () => null
    },
  })
  app.mount({})
  context.after(() => app.unmount())
  function choose(...names: string[]) {
    state.chooseFile({
      target: {
        files: names.map((name) => new File(['image'], name, { type: 'image/png' })),
        value: 'files',
      },
    } as unknown as Event)
  }
  return { state, choose, failures, revoked, app }
}

const asset = (name: string): LibraryAsset => ({
  id: name,
  name,
  kind: 'other',
  url: `/media/${name}`,
  size_bytes: 500,
  created_at: '2026-12-18T00:00:00Z',
})

test('部分失败后重试跳过成功项，非法文件不提交，卸载释放全部预览', async (context) => {
  const { state, choose, failures, revoked, app } = harness(context)
  await state.load()
  choose('first.png', 'retry.png')
  state.chooseFile({
    target: { files: [new File(['text'], 'bad.txt', { type: 'text/plain' })], value: '' },
  } as unknown as Event)
  const requests: string[] = []
  context.mock.method(libraryService, 'uploadAsset', async (_file, name) => {
    requests.push(name)
    if (name === 'retry' && requests.filter((value) => value === name).length === 1)
      throw new Error('暂时失败')
    return asset(name)
  })
  await state.upload()
  assert.deepEqual(
    state.queue.value.map((item) => item.status),
    ['done', 'error', 'invalid'],
  )
  assert.equal(failures.length, 1)
  await state.upload()
  assert.deepEqual(requests, ['first', 'retry', 'retry'])
  assert.equal(state.completed.value, 2)
  app.unmount()
  assert.equal(revoked.length, 2)
})

test('一张保存后达到容量上限，其余项保留错误，刷新与删除不会穿插上传', async (context) => {
  const { state, choose } = harness(context, 1)
  await state.load()
  choose('first.png')
  // 模拟选择后，其他标签页占用了一部分容量。
  state.data.value!.usage.max_count = 2
  choose('second.png')
  state.data.value!.usage.max_count = 1
  let resolve!: (value: LibraryAsset) => void
  let calls = 0
  context.mock.method(libraryService, 'uploadAsset', async () => {
    calls++
    return new Promise<LibraryAsset>((done) => (resolve = done))
  })
  const refresh = context.mock.method(libraryService, 'assets', async () => ({
    items: [asset('first')],
    usage: { count: 1, max_count: 1, bytes: 500, max_bytes: 100000 },
  }))
  const deletion = context.mock.method(libraryService, 'deleteAsset', async () => undefined)
  const uploading = state.upload()
  state.selectedDelete.value = asset('first')
  await Promise.all([state.load(), state.remove(), state.upload()])
  assert.equal(refresh.mock.callCount(), 0)
  assert.equal(deletion.mock.callCount(), 0)
  resolve(asset('first'))
  await uploading
  assert.equal(calls, 1)
  assert.equal(state.queue.value[0].status, 'done')
  assert.match(state.queue.value[1].error, /空间已满/)
  assert.equal(refresh.mock.callCount(), 1)
})

test('离开页面时在途上传不继续后续文件，也不重新加载旧账号列表', async (context) => {
  const { state, choose, app } = harness(context)
  await state.load()
  choose('first.png', 'second.png')
  let resolve!: (value: LibraryAsset) => void
  const upload = context.mock.method(
    libraryService,
    'uploadAsset',
    async () => new Promise<LibraryAsset>((done) => (resolve = done)),
  )
  const uploading = state.upload()
  app.unmount()
  resolve(asset('first'))
  await uploading
  assert.equal(upload.mock.callCount(), 1)
  assert.equal(state.queue.value.length, 0)
})
