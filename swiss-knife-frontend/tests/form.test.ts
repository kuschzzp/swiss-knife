/** 统一校验的边界：整数、协议地址、空白文本与渠道密钥保留条件。 */
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { firstFormError, integerError, textError, urlError } from '../src/shared/form.ts'
import { channelKeyRequired } from '../src/features/admin/channelForm.ts'
import type { AdminChannel, ChannelInput } from '../src/features/admin/types.ts'

test('数值校验拒绝空值、数值字符串、非整数及越界，允许零额度与负优先级', () => {
  for (const value of ['', null, undefined, '1', 1.5, NaN, Infinity, -1, 2147483648])
    assert.ok(integerError(value, '额度', 0, 2147483647))
  assert.equal(integerError(0, '额度', 0, 2147483647), '')
  assert.equal(integerError(2147483647, '额度', 0, 2147483647), '')
  assert.equal(integerError(-10, '优先级', -2147483648, 2147483647), '')
})

test('渠道允许 HTTP(S)，订阅仅接受 HTTPS，可选主页允许留空', () => {
  for (const value of ['', 'example.com', 'file:///tmp/key', 'ftp://example.com'])
    assert.ok(urlError(value, 'API 地址'))
  assert.equal(urlError('http://localhost:8000/v1', 'API 地址'), '')
  assert.equal(urlError(' https://api.example.com/v1 ', 'API 地址'), '')
  assert.ok(urlError('http://example.com/feed.json', '订阅地址', true))
  assert.equal(urlError('https://example.com/feed.json', '订阅地址', true), '')
  assert.equal(urlError(' ', '主页', true, true), '')
})

test('必填文本拒绝纯空白，首条错误按字段顺序提取', () => {
  assert.ok(textError('  \n ', '名称', 100))
  assert.ok(textError('abcd', '名称', 3))
  assert.equal(textError('  名称  ', '名称', 2), '')
  assert.equal(
    firstFormError({ name: [{ message: '请输入名称。' }], url: [{ message: '地址无效。' }] }),
    '请输入名称。',
  )
  assert.equal(firstFormError(null), '请检查表单中标记的字段。')
})

test('密钥仅在已有密钥、协议和源站一致时允许留空，路径变化可继续复用', () => {
  const channel = {
    has_api_key: true,
    protocol: 'openai',
    base_url: 'https://api.example.com/v1',
  } as AdminChannel
  const draft = { protocol: 'openai', base_url: 'https://api.example.com/v2' } as ChannelInput
  assert.equal(channelKeyRequired(channel, draft), false)
  assert.equal(channelKeyRequired(null, draft), true)
  assert.equal(channelKeyRequired({ ...channel, has_api_key: false }, draft), true)
  assert.equal(channelKeyRequired(channel, { ...draft, protocol: 'gemini' }), true)
  for (const base_url of [
    'https://other.example.com/v1',
    'http://api.example.com/v1',
    'https://api.example.com:8443/v1',
    'invalid',
  ])
    assert.equal(channelKeyRequired(channel, { ...draft, base_url }), true)
})
