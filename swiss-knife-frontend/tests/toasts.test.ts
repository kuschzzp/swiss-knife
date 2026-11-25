/** 消息反馈寿命回归：使用虚拟时钟，不需要实际等待或浏览器页面。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createToastStore, ERROR_TOAST_DURATION, TOAST_DURATION } from '../src/shared/toasts.ts'

function harness(context: import('node:test').TestContext) {
  context.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1000 })
  const store = createToastStore()
  context.after(store.clear)
  return store
}

test('成功消息三秒自动消失，空文字不产生空框', (context) => {
  const store = harness(context)
  store.success('   ')
  assert.equal(store.messages.value.length, 0)
  store.success(' 已删除渠道。 ')
  assert.equal(store.messages.value[0].message, '已删除渠道。')
  context.mock.timers.tick(TOAST_DURATION - 1)
  assert.equal(store.messages.value.length, 1)
  context.mock.timers.tick(1)
  assert.equal(store.messages.value.length, 0)
})

test('重复成功反馈复用同一消息并重新获得完整显示时间', (context) => {
  const store = harness(context)
  store.success('已删除模型配置。')
  const id = store.messages.value[0].id
  const revision = store.revision.value
  context.mock.timers.tick(2000)
  store.success('已删除模型配置。')
  assert.equal(store.messages.value.length, 1)
  assert.equal(store.messages.value[0].id, id)
  assert.ok(store.revision.value > revision)
  context.mock.timers.tick(TOAST_DURATION - 1)
  assert.equal(store.messages.value.length, 1)
  context.mock.timers.tick(1)
  assert.equal(store.messages.value.length, 0)
})

test('最多保留三条，手动关闭及清理不会残留旧回调', (context) => {
  const store = harness(context)
  for (const message of ['一', '二', '三', '四']) store.success(message)
  assert.deepEqual(
    store.messages.value.map((item) => item.message),
    ['二', '三', '四'],
  )
  store.dismiss(store.messages.value[1].id)
  assert.deepEqual(
    store.messages.value.map((item) => item.message),
    ['二', '四'],
  )
  store.clear()
  context.mock.timers.tick(TOAST_DURATION)
  assert.equal(store.messages.value.length, 0)
  store.success('新消息')
  context.mock.timers.tick(TOAST_DURATION - 1)
  assert.equal(store.messages.value[0].message, '新消息')
})

test('悬停和键盘焦点分别暂停，全部离开后继续剩余时间', (context) => {
  const store = harness(context)
  store.success('已删除生成记录。')
  const id = store.messages.value[0].id
  context.mock.timers.tick(1000)
  store.pause(id, 'pointer')
  context.mock.timers.tick(10_000)
  store.pause(id, 'focus')
  store.resume(id, 'pointer')
  context.mock.timers.tick(10_000)
  assert.equal(store.messages.value.length, 1)
  store.resume(id, 'focus')
  context.mock.timers.tick(1999)
  assert.equal(store.messages.value.length, 1)
  context.mock.timers.tick(1)
  assert.equal(store.messages.value.length, 0)
})

test('暂停中收到同一消息，恢复后从三秒重新计时', (context) => {
  const store = harness(context)
  store.success('已保存。')
  const id = store.messages.value[0].id
  context.mock.timers.tick(2000)
  store.pause(id)
  store.success('已保存。')
  context.mock.timers.tick(10_000)
  assert.equal(store.messages.value.length, 1)
  store.resume(id)
  context.mock.timers.tick(TOAST_DURATION - 1)
  assert.equal(store.messages.value.length, 1)
  context.mock.timers.tick(1)
  assert.equal(store.messages.value.length, 0)
})

test('错误消息有独立样式和 2.5 秒阅读时间，先于三秒的普通提示消失', (context) => {
  const store = harness(context)
  store.error('上游返回：无可用认证')
  store.info('已套用提示词，可以不上传参考图')
  assert.deepEqual(
    store.messages.value.map((item) => item.tone),
    ['error', 'info'],
  )
  context.mock.timers.tick(ERROR_TOAST_DURATION)
  assert.deepEqual(
    store.messages.value.map((item) => item.tone),
    ['info'],
  )
  context.mock.timers.tick(TOAST_DURATION - ERROR_TOAST_DURATION)
  assert.equal(store.messages.value.length, 0)
})

test('相同错误只显示一条，信息与错误同文不会被错误去重', (context) => {
  const store = harness(context)
  store.error('请求失败')
  const id = store.messages.value[0].id
  store.error(' 请求失败 ')
  assert.equal(store.messages.value.length, 1)
  assert.equal(store.messages.value[0].id, id)
  store.info('请求失败')
  assert.equal(store.messages.value.length, 2)
})
