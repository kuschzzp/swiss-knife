/** 管理端纯表单规则的回归测试：取消编辑隔离与导入边界不依赖浏览器。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  createLibraryEditDraft,
  parseLibraryImport,
  MAX_IMPORT_RECORDS,
} from '../src/features/admin/library/form.ts'
import type { AdminLibraryItem } from '../src/features/admin/library/types.ts'

const item: AdminLibraryItem = {
  id: 'fixture',
  title: '案例',
  description: '说明',
  category: '人像',
  tags: [],
  prompt: '{{风格}}',
  fields: [
    { key: '风格', label: '风格', type: 'select', options: ['胶片', '写实'], default: '胶片' },
  ],
  requires_reference: false,
  cover_url: null,
  cover_kind: 'illustration',
  source_name: '原创',
  source_url: '',
  author: '作者',
  license: '',
  favorite: false,
  status: 'draft',
}

test('编辑草稿及嵌套选项独立，取消前的改动不会污染列表', () => {
  const draft = createLibraryEditDraft(item)
  draft.title = '未提交标题'
  draft.fields[0].label = '新名称'
  draft.fields[0].options!.push('水彩')
  assert.equal(item.title, '案例')
  assert.equal(item.fields[0].label, '风格')
  assert.deepEqual(item.fields[0].options, ['胶片', '写实'])
  assert.equal(draft.fields[0].required, false)
})

test('素材导入接受纯数组或 CLI 报告，并保留原始记录给服务端校验', () => {
  const records = [{ id: 'case-1', prompt: '{{主体}}', source_url: 'https://example.com' }]
  assert.deepEqual(parseLibraryImport(JSON.stringify(records)), records)
  assert.deepEqual(parseLibraryImport(JSON.stringify({ records, parsed: 1 })), records)
})

test('素材导入拒绝空文件结构、畸形 JSON 与过大批次', () => {
  for (const value of [
    'null',
    '[]',
    '{}',
    '"text"',
    '{"records":{}}',
    JSON.stringify(Array(MAX_IMPORT_RECORDS + 1).fill({})),
  ]) {
    assert.throws(() => parseLibraryImport(value), /每次导入/)
  }
  assert.throws(() => parseLibraryImport('{'), SyntaxError)
})
