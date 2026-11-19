<script setup lang="ts">
/** 前台登录/注册表单：确认密码、服务端图形挑战和焦点恢复集中在表单边界。 */
import { computed, nextTick, ref, watch } from 'vue'
import {
  IconAperture,
  IconArrowRight,
  IconEye,
  IconEyeOff,
  IconLoader2,
  IconLock,
  IconRefresh,
  IconShieldCheck,
  IconUser,
  IconX,
} from '@tabler/icons-vue'
import { useStudio } from '../studio'
import { validateRegistrationPassword } from '../features/auth/registration'
import { useAuthCaptcha } from '../features/auth/useAuthCaptcha'

const { authMode, authenticate } = useStudio()
const dialog = ref<HTMLDialogElement | null>(null)
const usernameInput = ref<HTMLInputElement | null>(null)
const passwordInput = ref<HTMLInputElement | null>(null)
const confirmationInput = ref<HTMLInputElement | null>(null)
const captchaInput = ref<HTMLInputElement | null>(null)
const username = ref(''),
  password = ref(''),
  confirmation = ref('')
const showPassword = ref(false)
const showConfirmation = ref(false)
const invalidField = ref<'username' | 'password' | 'confirmation' | 'captcha' | null>(null)
const error = ref(''),
  busy = ref(false)
const { captcha, captchaAnswer, captchaLoading, captchaError, refreshCaptcha } = useAuthCaptcha(
  computed(() => authMode.value),
)
let trigger: HTMLElement | null = null

function clearError() {
  error.value = ''
  invalidField.value = null
}

watch(authMode, async (mode, previous) => {
  clearError()
  password.value = ''
  confirmation.value = ''
  captchaAnswer.value = ''
  showPassword.value = false
  showConfirmation.value = false
  await nextTick()
  if (mode && !dialog.value?.open) {
    trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null
    dialog.value?.showModal()
    usernameInput.value?.focus()
  } else if (!mode) {
    dialog.value?.close()
    trigger?.focus()
    trigger = null
    username.value = ''
  } else if (mode !== previous) usernameInput.value?.focus()
})

function close() {
  if (!busy.value) authMode.value = null
}

async function submit() {
  const mode = authMode.value
  if (!mode || busy.value || captchaLoading.value) return
  clearError()
  if (!username.value.trim()) {
    error.value = '请输入用户名。'
    invalidField.value = 'username'
    usernameInput.value?.focus()
    return
  }
  if (!password.value || (mode === 'register' && password.value.length < 8)) {
    error.value = mode === 'register' ? '请设置至少 8 个字符的密码。' : '请输入密码。'
    invalidField.value = 'password'
    passwordInput.value?.focus()
    return
  }
  if (mode === 'register') {
    const invalid = validateRegistrationPassword(password.value, confirmation.value)
    if (invalid) {
      error.value = invalid.message
      invalidField.value = invalid.field
      if (invalid.field === 'password') passwordInput.value?.focus()
      else confirmationInput.value?.focus()
      return
    }
  }
  if (!captcha.value || Date.parse(captcha.value.expires_at) <= Date.now()) {
    error.value = '验证码已失效，请填写刷新后的验证码。'
    invalidField.value = 'captcha'
    await refreshCaptcha()
    captchaInput.value?.focus()
    return
  }
  if (!captchaAnswer.value.trim()) {
    error.value = '请输入图片中的五位验证码。'
    invalidField.value = 'captcha'
    captchaInput.value?.focus()
    return
  }
  busy.value = true
  try {
    await authenticate(mode, username.value.trim(), password.value, {
      captcha_id: captcha.value!.id,
      captcha_answer: captchaAnswer.value.trim(),
      ...(mode === 'register' ? { password_confirmation: confirmation.value } : {}),
    })
  } catch (cause) {
    error.value = (cause as Error).message
    // 请求一旦到达服务端，挑战可能已消费；保留账号和密码，只刷新验证码。
    if (authMode.value === mode) {
      invalidField.value = 'captcha'
      await refreshCaptcha()
      await nextTick()
      captchaInput.value?.focus()
    }
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <dialog
    ref="dialog"
    class="modal auth-modal"
    aria-labelledby="auth-title"
    @cancel.prevent="close"
    @click.self="close"
  >
    <!-- 标题与关闭操作独立于表单滚动；短屏注册时仍可直接退出。 -->
    <div class="auth-layout">
      <header class="auth-header">
        <div class="auth-heading">
          <span class="auth-symbol" aria-hidden="true"><IconAperture /></span>
          <h2 id="auth-title">{{ authMode === 'register' ? '创建账号' : '登录折光' }}</h2>
        </div>
        <button
          class="icon-button auth-close"
          type="button"
          aria-label="关闭"
          :disabled="busy"
          @click="close"
        >
          <IconX aria-hidden="true" />
        </button>
      </header>
      <form
        id="account-auth-form"
        class="auth-form"
        :aria-busy="busy"
        novalidate
        @submit.prevent="submit"
      >
        <div class="auth-tabs" role="group" aria-label="账号操作">
          <button
            type="button"
            :aria-pressed="authMode === 'login'"
            :disabled="busy"
            @click="authMode = 'login'"
          >
            登录
          </button>
          <button
            type="button"
            :aria-pressed="authMode === 'register'"
            :disabled="busy"
            @click="authMode = 'register'"
          >
            注册
          </button>
        </div>
        <div class="field-stack">
          <label for="auth-username">用户名</label>
          <div class="auth-input" :class="{ 'has-error': invalidField === 'username' }">
            <IconUser aria-hidden="true" />
            <input
              id="auth-username"
              ref="usernameInput"
              v-model="username"
              name="username"
              required
              maxlength="150"
              placeholder="输入用户名"
              autocomplete="username"
              spellcheck="false"
              :readonly="busy"
              :aria-invalid="invalidField === 'username'"
              :aria-describedby="invalidField === 'username' ? 'auth-error' : undefined"
              @input="clearError"
            />
          </div>
        </div>
        <div class="field-stack">
          <label for="auth-password">密码</label>
          <div class="auth-input" :class="{ 'has-error': invalidField === 'password' }">
            <IconLock aria-hidden="true" />
            <input
              id="auth-password"
              ref="passwordInput"
              v-model="password"
              name="password"
              :type="showPassword ? 'text' : 'password'"
              required
              maxlength="256"
              :placeholder="authMode === 'register' ? '至少 8 个字符' : '输入密码'"
              :autocomplete="authMode === 'register' ? 'new-password' : 'current-password'"
              :readonly="busy"
              :aria-invalid="invalidField === 'password'"
              :aria-describedby="invalidField === 'password' ? 'auth-error' : undefined"
              @input="clearError"
            />
            <button
              class="icon-button"
              type="button"
              :aria-label="showPassword ? '隐藏密码' : '显示密码'"
              aria-controls="auth-password"
              :aria-pressed="showPassword"
              :disabled="busy"
              @click="showPassword = !showPassword"
            >
              <component :is="showPassword ? IconEyeOff : IconEye" aria-hidden="true" />
            </button>
          </div>
        </div>
        <div v-if="authMode === 'register'" class="field-stack">
          <label for="auth-confirmation">确认密码</label>
          <div class="auth-input" :class="{ 'has-error': invalidField === 'confirmation' }">
            <IconLock aria-hidden="true" />
            <input
              id="auth-confirmation"
              ref="confirmationInput"
              v-model="confirmation"
              name="password_confirmation"
              :type="showConfirmation ? 'text' : 'password'"
              required
              maxlength="256"
              placeholder="再次输入密码"
              autocomplete="new-password"
              :readonly="busy"
              :aria-invalid="invalidField === 'confirmation'"
              :aria-describedby="invalidField === 'confirmation' ? 'auth-error' : undefined"
              @input="clearError"
            />
            <button
              class="icon-button"
              type="button"
              :aria-label="showConfirmation ? '隐藏确认密码' : '显示确认密码'"
              aria-controls="auth-confirmation"
              :aria-pressed="showConfirmation"
              :disabled="busy"
              @click="showConfirmation = !showConfirmation"
            >
              <component :is="showConfirmation ? IconEyeOff : IconEye" aria-hidden="true" />
            </button>
          </div>
        </div>
        <div class="field-stack">
          <label for="auth-captcha">图形验证码</label>
          <div class="captcha-row">
            <div class="auth-input" :class="{ 'has-error': invalidField === 'captcha' }">
              <IconShieldCheck aria-hidden="true" />
              <input
                id="auth-captcha"
                ref="captchaInput"
                v-model="captchaAnswer"
                name="captcha"
                required
                maxlength="5"
                placeholder="输入五位字符"
                autocomplete="off"
                autocapitalize="characters"
                :spellcheck="false"
                :readonly="busy"
                :aria-invalid="invalidField === 'captcha'"
                :aria-describedby="invalidField === 'captcha' ? 'auth-error' : 'captcha-help'"
                @input="clearError"
              />
            </div>
            <button
              class="captcha-image"
              type="button"
              :disabled="busy || captchaLoading"
              aria-label="刷新图形验证码"
              @click="refreshCaptcha"
            >
              <img
                v-if="captcha"
                :src="captcha.image"
                alt="五位图形验证码"
                width="220"
                height="76"
              />
              <IconLoader2 v-else-if="captchaLoading" class="spinner" aria-hidden="true" />
              <span v-else>点击重试</span>
            </button>
          </div>
          <div id="captcha-help" class="captcha-help">
            <span>{{
              captchaLoading ? '正在加载验证码…' : '三分钟内有效，不区分大小写'
            }}</span><button
              class="text-button"
              type="button"
              :disabled="busy || captchaLoading"
              @click="refreshCaptcha"
            >
              <IconRefresh aria-hidden="true" />换一张
            </button>
          </div>
          <p v-if="captchaError" class="inline-message error" role="alert">{{ captchaError }}</p>
        </div>
        <p v-if="error" id="auth-error" class="inline-message error" role="alert">{{ error }}</p>
      </form>
      <!-- 操作区不参与字段滚动，短屏始终可以提交；form关联保留回车与原生表单语义。 -->
      <footer class="auth-footer">
        <button
          class="button primary auth-submit"
          type="submit"
          form="account-auth-form"
          :disabled="busy || captchaLoading || !captcha"
        >
          <span>{{ busy ? '正在提交…' : authMode === 'register' ? '创建账号' : '登录' }}</span>
          <IconLoader2 v-if="busy" class="spinner" aria-hidden="true" />
          <IconArrowRight v-else aria-hidden="true" />
        </button>
      </footer>
    </div>
  </dialog>
</template>

<style scoped>
/* 此处只控制账号弹窗，避免其他表单弹层继承登录页的尺寸与密度。 */
.auth-modal {
  width: min(420px, calc(100% - 32px));
  max-height: calc(100dvh - 32px);
  border: 1px solid #e3e7ee;
  border-radius: 18px;
  box-shadow: 0 24px 80px #10203a26;
}
.auth-modal::backdrop {
  background: #1723374d;
  backdrop-filter: blur(2px);
}
.auth-layout {
  display: flex;
  flex-direction: column;
  max-height: calc(100dvh - 34px);
}
.auth-header {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 24px 24px 0;
}
.auth-heading {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}
.auth-symbol {
  display: grid;
  place-items: center;
  flex: 0 0 32px;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  color: #fff;
  background: conic-gradient(from 30deg, #5499ff, #a888ee, #6fcddc, #5499ff);
}
.auth-symbol svg {
  width: 22px;
  height: 22px;
}
.auth-heading h2 {
  color: var(--ink);
  font-size: 20px;
  font-weight: 650;
  line-height: 1.4;
  letter-spacing: -0.025em;
}
.auth-close {
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 9px;
  color: #8993a3;
  background: transparent;
}
.auth-close:hover:not(:disabled) {
  color: var(--ink);
  background: #f2f5f9;
}
.auth-form {
  display: grid;
  gap: 18px;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 15px 26px 18px;
}
.auth-footer {
  flex: none;
  padding: 0 26px 26px;
}
.auth-tabs {
  display: flex;
  gap: 26px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 1px;
}
.auth-tabs button {
  position: relative;
  min-height: 40px;
  padding: 0 2px 11px;
  border: 0;
  border-radius: 0;
  color: #8390a1;
  background: transparent;
  font-size: 13px;
  font-weight: 550;
  transition: color var(--motion-fast);
}
.auth-tabs button::after {
  position: absolute;
  right: 0;
  bottom: -1px;
  left: 0;
  height: 2px;
  border-radius: 2px;
  background: transparent;
  content: '';
}
.auth-tabs button[aria-pressed='true'] {
  color: var(--blue);
}
.auth-tabs button[aria-pressed='true']::after {
  background: var(--blue);
}
.auth-tabs button:hover:not(:disabled) {
  color: var(--blue);
}
.auth-tabs button:focus-visible,
.auth-close:focus-visible,
.captcha-image:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 3px;
}
.field-stack {
  gap: 7px;
  font-weight: 500;
}
.field-stack > label {
  color: #46536a;
  font-size: 12px;
  font-weight: 550;
}
.auth-input {
  min-height: 46px;
  gap: 9px;
  padding: 0 3px 0 12px;
  border-color: #dfe5ed;
  border-radius: 10px;
  color: #909bab;
  background: #fbfcfe;
}
.auth-input:focus-within {
  background: #fff;
  box-shadow: 0 0 0 3px #096fdf12;
}
.auth-input > svg {
  flex: none;
  width: 17px;
  height: 17px;
}
.auth-input input {
  min-height: 44px;
  min-width: 0;
  font-size: 14px;
  font-weight: 400;
}
.auth-input input::placeholder {
  color: #a1aaba;
  font-size: 13px;
  font-weight: 400;
}
.auth-input .icon-button {
  flex: 0 0 40px;
  width: 40px;
  height: 40px;
  border-radius: 8px;
}
.auth-submit {
  position: relative;
  justify-content: center;
  width: 100%;
  min-height: 46px;
  margin-top: 2px;
  padding-inline: 46px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 550;
  box-shadow: 0 3px 8px #096fdf12;
}
.auth-submit > svg {
  position: absolute;
  right: 16px;
}
.captcha-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 126px;
  gap: 9px;
}
.captcha-image {
  display: grid;
  place-items: center;
  min-height: 46px;
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 10px;
  overflow: hidden;
  background: #f2f6fc;
  color: var(--muted);
  font-size: 12px;
}
.captcha-image img {
  width: 100%;
  height: 44px;
  object-fit: contain;
}
.captcha-row input {
  text-transform: uppercase;
  min-width: 0;
}
.captcha-help {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: var(--muted);
  font-size: 10px;
}
.captcha-help .text-button {
  min-height: 36px;
  font-size: 10px;
}
@media (max-width: 540px) {
  .auth-modal {
    width: min(420px, calc(100% - 24px));
    max-height: calc(100dvh - 24px);
    border-radius: 16px;
  }
  .auth-layout {
    max-height: calc(100dvh - 26px);
  }
  .auth-header {
    padding: 18px 18px 0;
  }
  .auth-form {
    padding: 12px 20px 16px;
    gap: 16px;
  }
  .auth-footer {
    padding: 0 20px 20px;
  }
  .auth-input input {
    font-size: 16px;
  }
}
@media (max-width: 370px) {
  .captcha-row {
    grid-template-columns: minmax(0, 1fr) 112px;
    gap: 7px;
  }
}
</style>
