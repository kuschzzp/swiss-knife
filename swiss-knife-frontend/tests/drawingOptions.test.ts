/** 从真实草稿到 HTTP 提交验证：模型变化保留四项设置，提交不会按模型元数据偷偷改写。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { effectScope, ref } from 'vue'
import { useDraft } from '../src/features/generation/useDraft.ts'
import { useGenerationSubmission } from '../src/features/generation/useGenerationSubmission.ts'
import { createStudio } from '../src/studio.ts'
import type { Model } from '../src/domain/types.ts'

const model = (id: number, reference = true): Model => ({
  id,
  name: `model-${id}`,
  sizes: ['1024x1024'],
  max_images: 1,
  supports_reference: reference,
  max_references: 8,
  quality_options: [],
  background_options: [],
})
const choices = {
  size: '864x1536',
  count: 8,
  quality: 'high' as const,
  background: 'transparent' as const,
}

test('switching models, refreshing a catalog and adding references preserve all drawing options', () => {
  const scope = effectScope()
  const models = ref([model(1, false), model(2)])
  const { draft, selectModel, appendReferences, removeReference, resetDraft } = scope.run(() =>
    useDraft(models),
  )!
  try {
    resetDraft()
    assert.equal(draft.size, 'auto')
    Object.assign(draft, choices)
    selectModel('1')
    selectModel('2')
    models.value = [model(1, false), { ...model(2), sizes: [], max_images: 1 }]
    selectModel('2')
    const [reference] = appendReferences([
      { source: 'upload', file: new File(['ref'], 'ref.png', { type: 'image/png' }) },
    ])
    assert.deepEqual(
      Object.fromEntries(
        Object.keys(choices).map((key) => [key, draft[key as keyof typeof choices]]),
      ),
      choices,
    )
    removeReference(reference!.id)
    assert.equal(draft.size, choices.size)
    assert.equal(draft.count, choices.count)
    assert.equal(draft.quality, choices.quality)
    assert.equal(draft.background, choices.background)
  } finally {
    scope.stop()
  }
})

test('advanced options and mask files are submitted with the selected model capabilities', async (context) => {
  const previousDocument = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', { configurable: true, value: { cookie: '' } })
  context.after(() => {
    if (previousDocument) Object.defineProperty(globalThis, 'document', previousDocument)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  const advanced: Model = {
    ...model(1),
    max_references: 16,
    output_formats: ['png', 'webp', 'jpeg'],
    supports_output_compression: true,
    complexity_options: ['low', 'medium', 'high'],
    moderation_options: ['auto', 'low'],
    supports_input_fidelity: true,
    supports_mask: true,
    supports_markup: true,
  }
  let captured: FormData | null = null
  context.mock.method(globalThis, 'fetch', async (input: unknown, init?: RequestInit) => {
    if (String(input).endsWith('/session/'))
      return new Response(
        JSON.stringify({ user: { username: 'tester', is_superuser: true }, quota: null }),
      )
    captured = init!.body as FormData
    return new Response(
      JSON.stringify({
        id: 'advanced-job',
        status: 'queued',
        created_at: '2026-11-19T00:00:00Z',
        images: [],
      }),
      { status: 202 },
    )
  })
  const scope = effectScope()
  const studio = scope.run(() => createStudio())!
  studio.session.value = { user: { username: 'tester', is_superuser: true }, quota: null }
  studio.ready.value = true
  studio.models.value = [advanced]
  Object.assign(studio.draft, choices, {
    model: '1',
    prompt: '高级参数提交',
    output_format: 'webp',
    output_compression: 75,
    complexity: 'medium',
    moderation: 'low',
    input_fidelity: 'high',
    markup: null,
  })
  studio.draft.references = [
    {
      id: 'reference',
      file: new File(['ref'], 'ref.png', { type: 'image/png' }),
      source: 'upload',
    },
  ]
  studio.draft.mask = new File(['mask'], 'mask.png', { type: 'image/png' })
  const error = ref('')
  const submission = useGenerationSubmission(
    studio,
    { name: 'history' } as never,
    { push: async () => {} } as never,
    error,
    () => {},
  )
  try {
    await submission.submit()
    assert.equal(error.value, '')
    assert.equal(studio.jobs.value[0]?.id, 'advanced-job')
    const body = captured!
    assert.equal(body.get('output_format'), 'webp')
    assert.equal(body.get('output_compression'), '75')
    assert.equal(body.get('complexity'), 'medium')
    assert.equal(body.get('moderation'), 'low')
    assert.equal(body.get('input_fidelity'), 'high')
    assert.equal(body.getAll('references').length, 1)
    assert.equal((body.get('mask') as File).name, 'mask.png')
    assert.equal(body.get('markup'), null)
  } finally {
    scope.stop()
  }
})

test('selected public options are posted unchanged despite sparse model capability metadata', async (context) => {
  const previousDocument = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', { configurable: true, value: { cookie: '' } })
  context.after(() => {
    if (previousDocument) Object.defineProperty(globalThis, 'document', previousDocument)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(globalThis, 'fetch', async (input: unknown, init?: RequestInit) => {
    if (String(input).endsWith('/session/'))
      return new Response(
        JSON.stringify({ user: { username: 'tester', is_superuser: true }, quota: null }),
      )
    assert.equal(String(input), '/api/jobs/')
    const body = init!.body as FormData
    assert.equal(body.get('size'), choices.size)
    assert.equal(body.get('count'), '8')
    assert.equal(body.get('quality'), choices.quality)
    assert.equal(body.get('background'), choices.background)
    return new Response(
      JSON.stringify({
        id: 'new-job',
        status: 'queued',
        created_at: '2026-11-19T00:00:00Z',
        images: [],
      }),
      { status: 202 },
    )
  })
  const scope = effectScope()
  const studio = scope.run(() => createStudio())!
  studio.session.value = { user: { username: 'tester', is_superuser: true }, quota: null }
  studio.ready.value = true
  studio.models.value = [model(1)]
  Object.assign(studio.draft, choices, { model: '1', prompt: '保持全部画图设置' })
  const error = ref('')
  const submission = useGenerationSubmission(
    studio,
    { name: 'history' } as never,
    { push: async () => {} } as never,
    error,
    () => {},
  )
  try {
    await submission.submit()
    assert.equal(error.value, '')
    assert.equal(studio.jobs.value[0]?.id, 'new-job')
  } finally {
    scope.stop()
  }
})
