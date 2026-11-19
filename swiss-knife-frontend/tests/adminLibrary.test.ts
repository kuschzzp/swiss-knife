/** 来源编辑取消后不得污染列表，提交体也不能携带后端调度状态。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createSourceDraft } from '../src/features/admin/library/form.ts'
import type { MaterialSource } from '../src/features/admin/library/types.ts'

test('新增订阅默认每天同步，关闭定时的配置可正常恢复', () => {
  assert.equal(createSourceDraft().sync_interval_hours, 24)
  const source: MaterialSource = {
    id: 'sample',
    name: '示例',
    url: 'https://example.com/prompts.json',
    homepage: '',
    enabled: false,
    built_in: false,
    sync_interval_hours: 0,
    item_count: 9,
    last_synced_at: null,
    next_sync_at: null,
    last_error: '',
    syncing: false,
  }
  const draft = createSourceDraft(source)
  draft.name = '尚未保存'
  assert.equal(source.name, '示例')
  assert.equal(draft.enabled, false)
  assert.equal(draft.sync_interval_hours, 0)
  assert.deepEqual(Object.keys(draft).sort(), [
    'enabled',
    'homepage',
    'name',
    'sync_interval_hours',
    'url',
  ])
})
