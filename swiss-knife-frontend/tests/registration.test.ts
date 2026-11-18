/** 注册确认的前端契约：输入问题定位正确字段，原始密码不被隐式改写。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { validateRegistrationPassword } from '../src/features/auth/registration.ts'

test('注册要求再次输入且逐字符一致，错误归属确认密码字段', () => {
  assert.equal(validateRegistrationPassword('valid-password', '')?.field, 'confirmation')
  assert.equal(
    validateRegistrationPassword('valid-password', 'wrong-password')?.field,
    'confirmation',
  )
  assert.equal(
    validateRegistrationPassword('valid-password', 'valid-password ')?.field,
    'confirmation',
  )
  assert.equal(validateRegistrationPassword('valid-password', 'valid-password'), null)
})
test('密码长度与非纯数字规则在前端即时检查并定位密码字段', () => {
  for (const password of ['short', 'a'.repeat(257), '12345678', '１２３４５６７８', '١٢٣٤٥٦٧٨']) {
    assert.equal(validateRegistrationPassword(password, password)?.field, 'password')
  }
  assert.equal(validateRegistrationPassword('  word pass  ', '  word pass  '), null)
})

test('所有认证请求必须附带验证码，仅注册附带确认密码', async (context) => {
  const { createStudio } = await import('../src/studio.ts')
  const calls: { path: string; body: unknown }[] = []
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'document')
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: { cookie: '', hidden: false },
  })
  context.after(() => {
    if (previous) Object.defineProperty(globalThis, 'document', previous)
    else Reflect.deleteProperty(globalThis, 'document')
  })
  context.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, init?: RequestInit) => {
      const path = String(input)
      if (path.endsWith('/register/') || path.endsWith('/login/')) {
        calls.push({ path, body: JSON.parse(String(init?.body)) })
        return Response.json({ user: { username: 'member', is_superuser: false }, quota: null })
      }
      if (path.endsWith('/models/')) return Response.json([])
      if (path.endsWith('/jobs/?page=1')) return Response.json({ items: [], next_page: null })
      throw Error('Unexpected request ' + path)
    },
  )
  const studio = createStudio()
  const verification = {
    password_confirmation: 'valid-password',
    captcha_id: 'challenge-id',
    captcha_answer: 'Q7M4K',
  }
  await studio.authenticate('register', 'member', 'valid-password', verification)
  await studio.authenticate('login', 'member', 'valid-password', verification)
  await studio.authenticate('admin/login', 'member', 'valid-password', verification)
  assert.deepEqual(calls[0]?.body, {
    username: 'member',
    password: 'valid-password',
    ...verification,
  })
  for (const call of calls.slice(1)) {
    assert.deepEqual(call.body, {
      username: 'member',
      password: 'valid-password',
      captcha_id: verification.captcha_id,
      captcha_answer: verification.captcha_answer,
    })
  }
})
