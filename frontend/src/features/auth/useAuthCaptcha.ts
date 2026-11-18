/** 所有认证表单共享验证码生命周期；发放串行化，避免旧响应覆盖浏览器绑定Cookie。 */
import { onScopeDispose, ref, watch } from 'vue'
import type { Ref } from 'vue'
import { api } from '../../shared/http.ts'
import type { RegistrationCaptcha } from '../../domain/types.ts'

export type CaptchaPurpose = 'register' | 'login' | 'admin/login'
let issuanceQueue: Promise<void> = Promise.resolve()

export function useAuthCaptcha(
  purpose: Readonly<Ref<CaptchaPurpose | null>>,
  load: (path: string) => Promise<RegistrationCaptcha> = api,
) {
  const captcha = ref<RegistrationCaptcha | null>(null)
  const captchaAnswer = ref('')
  const captchaLoading = ref(false)
  const captchaError = ref('')
  let version = 0
  let expiry: ReturnType<typeof setTimeout> | undefined

  function reset() {
    version++
    clearTimeout(expiry)
    captcha.value = null
    captchaAnswer.value = ''
    captchaError.value = ''
    captchaLoading.value = false
  }

  async function refreshCaptcha() {
    reset()
    const current = version
    const target = purpose.value
    if (!target) return
    captchaLoading.value = true
    // 即使切换模式也等前一个响应写完Cookie，再为当前模式获取新挑战。
    const request = issuanceQueue.then(async () => {
      if (current !== version || target !== purpose.value) return
      try {
        const next = await load(`${target}/captcha/`)
        if (current !== version || target !== purpose.value) return
        const remaining = Date.parse(next.expires_at) - Date.now()
        if (!Number.isFinite(remaining) || remaining <= 0) {
          throw new Error('验证码已失效，请换一张。')
        }
        captcha.value = next
        expiry = setTimeout(
          () => {
            captcha.value = null
            captchaAnswer.value = ''
            captchaError.value = '验证码已过期，请换一张。'
          },
          Math.min(remaining, 180_000),
        )
      } catch (cause) {
        if (current === version) {
          captchaError.value = cause instanceof Error ? cause.message : '验证码加载失败，请重试。'
        }
      } finally {
        if (current === version) captchaLoading.value = false
      }
    })
    issuanceQueue = request.catch(() => {})
    await request
  }

  watch(purpose, () => void refreshCaptcha(), { immediate: true, flush: 'sync' })
  onScopeDispose(reset)
  return { captcha, captchaAnswer, captchaLoading, captchaError, refreshCaptcha }
}
