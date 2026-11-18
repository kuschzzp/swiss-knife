/** 私人姿势保存的真实请求契约、可编辑文档恢复和历史WebP素材兼容回归。 */
import { test } from 'node:test'
import type { TestContext } from 'node:test'
import assert from 'node:assert/strict'
import { createPoseState } from '../src/features/poses/poses.ts'
import { editablePose, personalPoseExport, poseService } from '../src/features/poses/service.ts'
import type { PersonalPose } from '../src/features/poses/service.ts'

function asset(): PersonalPose {
  return {
    id: '11111111-1111-4111-8111-111111111111',
    name: '我的坐姿',
    kind: 'pose',
    url: '/api/library/assets/11111111-1111-4111-8111-111111111111/image/?v=22222222-2222-4222-8222-222222222222',
    created_at: '2026-11-17T00:00:00Z',
    size_bytes: 100,
    pose_document: createPoseState('standing'),
  }
}
function cookie(t: TestContext) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: 'csrftoken=pose-csrf' },
  })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
}

test('私人姿势恢复独立的关节快照，历史纯图片和损坏文档不会伪装成可编辑姿势', () => {
  const original = asset()
  const restored = editablePose(original)!
  assert.equal(restored.name, original.name)
  restored.rotations.head.x = 20
  assert.equal(original.pose_document!.rotations.head.x, 0)
  assert.equal(editablePose({ ...original, pose_document: null }), null)
  const invalid = asset()
  invalid.pose_document!.rotations.head.x = 10000
  assert.equal(editablePose(invalid), null)
})

test('创建和编辑同时持久化姿势图片、名称和完整关节文档，编辑更新原素材', async (t) => {
  cookie(t)
  const requests: { url: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (url: string, options: RequestInit) => {
    requests.push({ url, options })
    return Response.json(asset())
  })
  const state = createPoseState('standing')
  state.name = ' 自定义姿势 '
  state.rotations.leftShoulder.x = 30
  const file = new File(['pose-png'], 'pose.png', { type: 'image/png' })
  await poseService.save(file, state)
  await poseService.save(file, state, asset().id)
  assert.deepEqual(
    requests.map((request) => [request.url, request.options.method]),
    [
      ['/api/library/assets/', 'POST'],
      [`/api/library/assets/${asset().id}/`, 'PATCH'],
    ],
  )
  for (const { options } of requests) {
    assert.equal(new Headers(options.headers).get('X-CSRFToken'), 'pose-csrf')
    const data = options.body as FormData
    assert.equal(data.get('name'), '自定义姿势')
    assert.equal(data.get('kind'), 'pose')
    assert.equal((data.get('image') as File).type, 'image/png')
    assert.equal(JSON.parse(data.get('pose_document') as string).rotations.leftShoulder.x, 30)
  }
})

test('私人图库仅展示姿势分类，使用服务端WebP时保留实际MIME与姿势说明', async (t) => {
  const personal = asset()
  t.mock.method(globalThis, 'fetch', async (url: string) => {
    if (url === '/api/library/assets/')
      return Response.json({
        items: [personal, { ...personal, id: 'other', kind: 'person' }],
        usage: {},
      })
    assert.equal(url, personal.url)
    return new Response(new Blob(['webp-pixels'], { type: 'image/webp' }))
  })
  const items = await poseService.list()
  assert.equal(items.length, 1)
  const exported = await personalPoseExport(personal)
  assert.equal(exported.file.type, 'image/webp')
  assert.equal(exported.file.name, '我的坐姿.webp')
  assert.match(exported.description, /我的坐姿/)
})

test('私人图片访问失效和姿势更新失败保留可识别错误，不返回虚假成功', async (t) => {
  cookie(t)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ error: '素材已删除' }, { status: 404 }),
  )
  await assert.rejects(personalPoseExport(asset()), /读取失败/)
  await assert.rejects(
    poseService.save(new File(['png'], 'pose.png'), createPoseState(), 'missing'),
    /素材已删除/,
  )
})
