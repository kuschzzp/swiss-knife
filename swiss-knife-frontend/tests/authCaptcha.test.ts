/** 验证码生命周期契约：Cookie发放串行、切换用途忽略旧结果、过期与离开清理。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { setImmediate } from 'node:timers/promises'
import { effectScope, ref } from 'vue'
import { useAuthCaptcha } from '../src/features/auth/useAuthCaptcha.ts'
import type { CaptchaPurpose } from '../src/features/auth/useAuthCaptcha.ts'
import type { RegistrationCaptcha } from '../src/domain/types.ts'

function challenge(id: string, expires = Date.now() + 180_000): RegistrationCaptcha {
  return { id, image: 'data:image/png;base64,test', expires_at: new Date(expires).toISOString() }
}

test('刷新及用途切换必须等在途响应完成，旧图片不会覆盖新用途', async (context) => {
  const scope = effectScope()
  context.after(() => scope.stop())
  const purpose = ref<CaptchaPurpose | null>('login')
  const calls: string[] = []
  let resolveOld!: (value: RegistrationCaptcha) => void
  const state = scope.run(() =>
    useAuthCaptcha(purpose, (path) => {
      calls.push(path)
      if (calls.length === 1)
        return new Promise((resolve) => {
          resolveOld = resolve
        })
      return Promise.resolve(challenge('current'))
    }),
  )!
  await setImmediate()
  assert.deepEqual(calls, ['login/captcha/'])
  state.captchaAnswer.value = 'OLD'
  purpose.value = 'register'
  const pending = state.refreshCaptcha()
  assert.equal(state.captchaAnswer.value, '')
  await setImmediate()
  assert.equal(calls.length, 1)
  resolveOld(challenge('old'))
  await pending
  assert.deepEqual(calls, ['login/captcha/', 'register/captcha/'])
  assert.equal(state.captcha.value?.id, 'current')
  assert.equal(state.captchaLoading.value, false)
  purpose.value = null
  assert.equal(state.captcha.value, null)
})

test('离开表单后晚到的图片被丢弃；网络失败可以重新请求', async (context) => {
  const scope = effectScope()
  context.after(() => scope.stop())
  const purpose = ref<CaptchaPurpose | null>('admin/login')
  let resolveImage!: (value: RegistrationCaptcha) => void
  let count = 0
  const state = scope.run(() =>
    useAuthCaptcha(purpose, async () => {
      count++
      if (count === 1)
        return new Promise((resolve) => {
          resolveImage = resolve
        })
      if (count === 2) throw Error('图片加载失败')
      return challenge('recovered')
    }),
  )!
  await setImmediate()
  purpose.value = null
  resolveImage(challenge('late'))
  await setImmediate()
  assert.equal(state.captcha.value, null)
  assert.equal(state.captchaLoading.value, false)
  purpose.value = 'admin/login'
  await setImmediate()
  assert.equal(state.captchaError.value, '图片加载失败')
  await state.refreshCaptcha()
  assert.equal(state.captcha.value?.id, 'recovered')
  assert.equal(state.captchaError.value, '')
})

test('三分钟过期后清空图片和答案，不允许保留可提交的旧挑战', async (context) => {
  context.mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1000 })
  const scope = effectScope()
  context.after(() => scope.stop())
  const state = scope.run(() =>
    useAuthCaptcha(ref<CaptchaPurpose | null>('login'), async () => challenge('expiring')),
  )!
  await setImmediate()
  state.captchaAnswer.value = 'Q7M4K'
  context.mock.timers.tick(179_999)
  assert.equal(state.captcha.value?.id, 'expiring')
  context.mock.timers.tick(1)
  assert.equal(state.captcha.value, null)
  assert.equal(state.captchaAnswer.value, '')
  assert.match(state.captchaError.value, /过期/)
})
