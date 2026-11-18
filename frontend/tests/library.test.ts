import { test } from 'node:test'
import assert from 'node:assert/strict'
import { promptSegments, renderTemplate, safeSourceUrl } from '../src/features/library/template.ts'
test('Chinese and dotted template variables are replaced once as plain text', () => {
  assert.equal(
    renderTemplate('{{ 主体 }} / {{style.name}} / {{missing}}', {
      主体: '{{style.name}}',
      'style.name': 'ink',
    }),
    '{{style.name}} / ink / {{missing}}',
  )
  assert.equal(
    renderTemplate('{{补充要求}}', { 补充要求: '<script>alert(1)</script>' }),
    '<script>alert(1)</script>',
  )
  assert.equal(renderTemplate('{{toString}}', {}), '{{toString}}')
})
test('source links reject code and embedded credentials', () => {
  for (const value of [
    'javascript:alert(1)',
    'data:text/html,hi',
    'https://name:secret@example.com',
    '/relative',
  ])
    assert.equal(safeSourceUrl(value), undefined)
  assert.equal(safeSourceUrl('https://example.com/post'), 'https://example.com/post')
})
test('source parameter marks preserve every character and keep unknown HTML inert', () => {
  const original =
    '[STYLE]\n[SUBJECT] + {用户自拍} + {{unknown}} + <img src=x onerror=alert(1)>\n' +
    '长文'.repeat(4200)
  const segments = promptSegments(original)
  assert.equal(segments.map((segment) => segment.text).join(''), original)
  assert.equal(segments.find((segment) => segment.text === '[STYLE]')?.kind, 'text')
  assert.equal(segments.find((segment) => segment.text === '[SUBJECT]')?.kind, 'parameter')
  assert.equal(segments.find((segment) => segment.text === '{用户自拍}')?.kind, 'reference')
  assert.equal(segments.find((segment) => segment.text === '{{unknown}}')?.kind, 'parameter')
  assert.ok(segments.some((segment) => segment.kind === 'text' && segment.text.includes('<img')))
})
