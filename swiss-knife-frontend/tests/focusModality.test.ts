import assert from 'node:assert/strict'
import { test } from 'node:test'
import { installFocusModality } from '../src/shared/focusModality.ts'

function fixture() {
  const attributes = new Map<string, string>()
  const document = Object.assign(new EventTarget(), {
    documentElement: {
      getAttribute: (name: string) => attributes.get(name) ?? null,
      setAttribute: (name: string, value: string) => attributes.set(name, value),
      removeAttribute: (name: string) => attributes.delete(name),
    },
  })
  const dispose = installFocusModality(document as unknown as Document)
  return {
    mode: () => document.documentElement.getAttribute('data-focus-modality'),
    pointer: () => document.dispatchEvent(new Event('pointerdown')),
    key: (key: string, options: Partial<KeyboardEvent> = {}) =>
      document.dispatchEvent(Object.assign(new Event('keydown'), { key, ...options })),
    dispose,
  }
}

test('鼠标打开后 Escape 关闭保持鼠标模式，继续 Tab 导航恢复键盘反馈', () => {
  const page = fixture()
  page.pointer()
  page.key('Escape')
  assert.equal(page.mode(), 'pointer')
  page.key('Tab')
  assert.equal(page.mode(), 'keyboard')
  page.dispose()
})

test('键盘打开后 Escape 关闭仍保留键盘反馈，再次点击切回鼠标模式', () => {
  const page = fixture()
  page.key('Tab')
  page.key('Enter')
  page.key('Escape')
  assert.equal(page.mode(), 'keyboard')
  page.pointer()
  assert.equal(page.mode(), 'pointer')
  page.dispose()
})

test('文字输入、组合输入和系统快捷键不误切换导航方式，方向键导航仍可用', () => {
  const page = fixture()
  page.pointer()
  page.key('a')
  page.key('Enter', { isComposing: true })
  page.key('ArrowLeft', { metaKey: true })
  assert.equal(page.mode(), 'pointer')
  page.key('ArrowDown')
  assert.equal(page.mode(), 'keyboard')
  page.dispose()
})

test('释放监听器后不残留全局状态或响应后续输入', () => {
  const page = fixture()
  page.dispose()
  page.pointer()
  page.key('Tab')
  assert.equal(page.mode(), null)
})
