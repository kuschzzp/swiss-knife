<script setup lang="ts">
/**
 * 后台认证边界：先确认会话，再选择登录页或异步加载管理台。
 * 会话校验失败与未登录是不同状态，避免网络延迟时闪现登录表单或错误跳转。
 */
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  IconAlertCircle,
  IconAperture,
  IconArrowLeft,
  IconArrowRight,
  IconEye,
  IconEyeOff,
  IconLoader2,
  IconLock,
  IconRefresh,
  IconShieldLock,
  IconUser,
} from '@tabler/icons-vue'
import { useStudio } from '../studio'
import { adminAccessState } from '../domain/adminAccess'
import AdminSessionState from '../components/AdminSessionState.vue'
import LoginArtwork from '../components/LoginArtwork.vue'
import { useAuthCaptcha } from '../features/auth/useAuthCaptcha'

const AdminView = defineAsyncComponent({
  loader: () => import('./AdminView.vue'),
  loadingComponent: AdminSessionState,
  errorComponent: AdminSessionState,
  delay: 0,
  timeout: 20_000,
})
const route = useRoute()
const router = useRouter()
const { session, ready, sessionError, initialize, authenticate } = useStudio()
const access = computed(() =>
  adminAccessState(
    ready.value,
    sessionError.value,
    !!session.value.user?.is_superuser,
    route.name === 'admin-login',
  ),
)
const username = ref('')
const password = ref('')
const usernameInput = ref<HTMLInputElement | null>(null)
const passwordInput = ref<HTMLInputElement | null>(null)
const captchaInput = ref<HTMLInputElement | null>(null)
const { captcha, captchaAnswer, captchaLoading, captchaError, refreshCaptcha } = useAuthCaptcha(
  computed(() => (access.value === 'signin' ? 'admin/login' : null)),
)
const showPassword = ref(false)
const focusedField = ref<'username' | 'password' | null>(null)
const busy = ref(false)
const error = ref('')
const invalid = ref<'username' | 'password' | 'captcha' | null>(null)
const usernameError = computed(() => (invalid.value === 'username' ? '请输入管理员账号。' : ''))
const passwordError = computed(() => (invalid.value === 'password' ? '请输入密码。' : ''))

watch(
  [access, () => route.name],
  ([state, name]) => {
    if (state !== 'signin') {
      password.value = ''
      showPassword.value = false
    }
    const query = { ...route.query }
    if (state === 'signin' && name === 'admin') void router.replace({ name: 'admin-login', query })
    if (state === 'redirecting') void router.replace({ name: 'admin', query })
  },
  { immediate: true },
)

function clearFeedback() {
  error.value = ''
  invalid.value = null
}

/** 仅在确认未登录时提交管理员认证，字段错误通过焦点与关联提示反馈。 */
async function submit() {
  if (busy.value || captchaLoading.value || access.value !== 'signin') return
  clearFeedback()
  if (!username.value.trim() || !password.value) {
    invalid.value = username.value.trim() ? 'password' : 'username'
    await nextTick()
    const input = invalid.value === 'username' ? usernameInput.value : passwordInput.value
    input?.focus()
    return
  }

  if (!captcha.value || Date.parse(captcha.value.expires_at) <= Date.now()) {
    error.value = '验证码已失效，请填写刷新后的验证码。'
    invalid.value = 'captcha'
    await refreshCaptcha()
    await nextTick()
    captchaInput.value?.focus()
    return
  }
  if (!captchaAnswer.value.trim()) {
    error.value = '请输入图片中的五位验证码。'
    invalid.value = 'captcha'
    captchaInput.value?.focus()
    return
  }

  busy.value = true
  try {
    await authenticate('admin/login', username.value.trim(), password.value, {
      captcha_id: captcha.value.id,
      captcha_answer: captchaAnswer.value.trim(),
    })
    username.value = ''
    password.value = ''
    showPassword.value = false
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '登录失败，请重试。'
    // 密码错误和权限拒绝也会消费验证码；保留原表单，只更新挑战。
    if (access.value === 'signin') {
      invalid.value = 'captcha'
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
  <AdminSessionState
    v-if="access === 'checking' || access === 'redirecting'"
    :mode="access === 'checking' ? 'checking' : 'opening'"
  />
  <AdminSessionState
    v-else-if="access === 'unavailable'"
    mode="unavailable"
    :message="sessionError"
    @retry="initialize"
  />
  <AdminView v-else-if="access === 'authorized'" />
  <div v-else class="admin-signin">
    <!-- 品牌直接嵌入全屏构图，不额外占用一整行导航高度。 -->
    <div class="signin-wordmark">
      <span class="signin-mark"><IconAperture aria-hidden="true" /></span>
      <strong>折光</strong>
      <span class="signin-brand-label">管理台</span>
    </div>
    <LoginArtwork
      :password-focused="focusedField === 'password'"
      :password-visible="showPassword"
    />
    <main class="signin-main" aria-labelledby="admin-login-title">
      <nav class="signin-navigation" aria-label="登录页导航">
        <RouterLink :to="{ name: 'workspace' }" class="signin-back">
          <IconArrowLeft aria-hidden="true" /> 返回创作台
        </RouterLink>
      </nav>
      <div class="signin-panel">
        <div class="signin-title">
          <span class="signin-access-label"><IconShieldLock aria-hidden="true" /> 管理员入口</span>
          <h1 id="admin-login-title">管理台登录</h1>
        </div>
        <p v-if="session.user && !session.user.is_superuser" class="signin-notice" role="status">
          <IconAlertCircle aria-hidden="true" /> 当前账号没有管理权限。
        </p>

        <form class="signin-form" :aria-busy="busy" novalidate @submit.prevent="submit">
          <div class="signin-field">
            <label for="admin-username">管理员账号</label>
            <div class="signin-input" :class="{ invalid: usernameError }">
              <IconUser aria-hidden="true" />
              <input
                id="admin-username"
                ref="usernameInput"
                v-model.trim="username"
                name="username"
                placeholder="请输入管理员账号"
                required
                maxlength="150"
                autocomplete="username"
                autocapitalize="none"
                spellcheck="false"
                :readonly="busy"
                :aria-invalid="!!usernameError"
                :aria-describedby="usernameError ? 'admin-username-error' : undefined"
                @input="clearFeedback"
                @focus="focusedField = 'username'"
                @blur="focusedField = null"
              />
            </div>
            <p v-if="usernameError" id="admin-username-error" class="signin-field-error">
              {{ usernameError }}
            </p>
          </div>
          <div class="signin-field">
            <label for="admin-password">密码</label>
            <div class="signin-input" :class="{ invalid: passwordError }">
              <IconLock aria-hidden="true" />
              <input
                id="admin-password"
                ref="passwordInput"
                v-model="password"
                name="password"
                :type="showPassword ? 'text' : 'password'"
                placeholder="请输入密码"
                required
                maxlength="256"
                autocomplete="current-password"
                :readonly="busy"
                :aria-invalid="!!passwordError"
                :aria-describedby="passwordError ? 'admin-password-error' : undefined"
                @input="clearFeedback"
                @focus="focusedField = 'password'"
                @blur="focusedField = null"
              />
              <button
                class="signin-toggle"
                type="button"
                :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                aria-controls="admin-password"
                :aria-pressed="showPassword"
                :disabled="busy"
                @click="showPassword = !showPassword"
              >
                <component :is="showPassword ? IconEyeOff : IconEye" aria-hidden="true" />
              </button>
            </div>
            <p v-if="passwordError" id="admin-password-error" class="signin-field-error">
              {{ passwordError }}
            </p>
          </div>
          <div class="signin-field">
            <label for="admin-captcha">图形验证码</label>
            <div class="signin-captcha-row">
              <div class="signin-input" :class="{ invalid: invalid === 'captcha' }">
                <IconShieldLock aria-hidden="true" />
                <input
                  id="admin-captcha"
                  ref="captchaInput"
                  v-model="captchaAnswer"
                  name="captcha"
                  placeholder="输入五位字符"
                  required
                  maxlength="5"
                  autocomplete="off"
                  autocapitalize="characters"
                  :spellcheck="false"
                  :readonly="busy"
                  :aria-invalid="invalid === 'captcha'"
                  :aria-describedby="
                    invalid === 'captcha' ? 'admin-auth-error' : 'admin-captcha-help'
                  "
                  @input="clearFeedback"
                  @focus="focusedField = null"
                />
              </div>
              <button
                class="signin-captcha-image"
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
                <IconLoader2 v-else-if="captchaLoading" class="signin-loading" aria-hidden="true" />
                <span v-else>点击重试</span>
              </button>
            </div>
            <div id="admin-captcha-help" class="signin-captcha-help">
              <span>{{ captchaLoading ? '正在加载验证码…' : '三分钟内有效，不区分大小写' }}</span>
              <button
                class="text-button"
                type="button"
                :disabled="busy || captchaLoading"
                @click="refreshCaptcha"
              >
                <IconRefresh aria-hidden="true" />换一张
              </button>
            </div>
            <p v-if="captchaError" class="signin-field-error" role="alert">{{ captchaError }}</p>
          </div>
          <Transition name="signin-feedback">
            <p v-if="error" id="admin-auth-error" class="signin-error" role="alert">
              <IconAlertCircle aria-hidden="true" /> {{ error }}
            </p>
          </Transition>
          <button
            class="signin-submit button primary"
            type="submit"
            :disabled="busy || captchaLoading || !captcha"
          >
            <span>{{ busy ? '正在登录…' : '登录管理台' }}</span>
            <IconLoader2 v-if="busy" class="signin-loading" aria-hidden="true" />
            <IconArrowRight v-else aria-hidden="true" />
          </button>
        </form>
      </div>
      <footer class="signin-meta">
        <IconShieldLock aria-hidden="true" /><span>仅限站点管理员访问</span>
      </footer>
    </main>
  </div>
</template>

<style scoped>
/* 两个区域直接铺满视口，品牌和返回入口分别归属插画与表单。 */
.admin-signin {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  min-height: 100dvh;
  color: var(--ink);
  background: #fff;
}
.signin-wordmark {
  position: absolute;
  z-index: 2;
  top: 32px;
  left: 40px;
  display: flex;
  align-items: center;
  gap: 10px;
  color: #f3f7ff;
  font-size: 20px;
}
.signin-mark {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px solid #ffffff26;
  border-radius: 11px;
  background: #ffffff0d;
  color: #d5eaff;
}
.signin-mark svg {
  width: 24px;
  height: 24px;
}
.signin-brand-label {
  margin-left: 6px;
  padding-left: 16px;
  border-left: 1px solid #ffffff2b;
  color: #a9bdd9;
  font-size: 12px;
  font-weight: 400;
}
.signin-main {
  display: grid;
  grid-template-rows: auto 1fr auto;
  min-width: 0;
  min-height: 100dvh;
  padding: 28px clamp(32px, 4.5vw, 80px) 26px;
  background: #fff;
}
.signin-navigation {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  min-height: 44px;
}
.signin-back {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 40px;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  color: #59667a;
  font-size: 12px;
  transition:
    color 0.16s,
    background-color 0.16s,
    border-color 0.16s;
}
.signin-back:hover {
  border-color: #bdd6f3;
  background: #f5f9ff;
  color: var(--blue);
}
.signin-back:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 3px;
}
.signin-back svg {
  width: 15px;
  height: 15px;
}
.signin-panel {
  align-self: center;
  justify-self: center;
  width: min(100%, 380px);
  margin-block: 40px;
}
.signin-title {
  display: grid;
  justify-items: start;
  gap: 16px;
}
.signin-access-label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: #5a6f8a;
  font-size: 12px;
}
.signin-access-label svg {
  width: 16px;
  height: 16px;
  color: var(--blue);
}
.signin-title h1 {
  font-size: 30px;
  line-height: 1.35;
  font-weight: 650;
  letter-spacing: -0.035em;
}
.signin-form {
  display: grid;
  gap: 20px;
  margin-top: 32px;
}
.signin-field {
  display: grid;
  gap: 8px;
}
.signin-field label {
  font-size: 13px;
  font-weight: 550;
  color: #39445a;
}
.signin-input {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 48px;
  padding-left: 14px;
  border: 1px solid #dfe5ee;
  border-radius: 10px;
  color: #8692a7;
  background: #fbfcfe;
  transition:
    border-color 0.18s,
    box-shadow 0.18s,
    background-color 0.18s;
}
.signin-input:focus-within {
  border-color: var(--blue);
  background: #fff;
  box-shadow: 0 0 0 3px var(--blue-tint);
  color: var(--blue);
}
.signin-input.invalid {
  border-color: #db536b;
}
.signin-input input {
  width: 0;
  flex: 1;
  min-width: 0;
  min-height: 46px;
  padding: 0 10px 0 0;
  border: 0;
  outline: 0;
  color: var(--ink);
  background: transparent;
  font-size: 14px;
}
.signin-input input::placeholder {
  color: #8a96a8;
  font-size: 13px;
}
.signin-input svg {
  width: 17px;
  height: 17px;
  flex: none;
}
.signin-toggle {
  display: grid;
  place-items: center;
  flex: 0 0 44px;
  min-height: 44px;
  padding: 0;
  border: 0;
  border-radius: 9px;
  color: #66768d;
  background: transparent;
}
.signin-toggle:hover:not(:disabled) {
  color: var(--ink);
  background: #edf1f7;
}
.signin-toggle:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: -5px;
}
.signin-submit {
  position: relative;
  width: 100%;
  min-height: 48px;
  margin-top: 4px;
  padding-inline: 48px;
  border-radius: 10px;
  justify-content: center;
}
.signin-submit > svg {
  position: absolute;
  right: 18px;
}
.signin-captcha-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 126px;
  gap: 10px;
}
.signin-captcha-image {
  display: grid;
  place-items: center;
  padding: 0;
  border: 1px solid #dfe5ee;
  border-radius: 10px;
  overflow: hidden;
  background: #f2f6fc;
  color: var(--muted);
  font-size: 12px;
}
.signin-captcha-image img {
  width: 100%;
  height: 46px;
  object-fit: contain;
}
.signin-captcha-help {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--muted);
  font-size: 10px;
}
.signin-captcha-help .text-button {
  min-height: 36px;
  font-size: 10px;
}
.signin-captcha-image:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 3px;
}
.signin-error,
.signin-notice {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 11px 12px;
  border: 1px solid #f2d0d4;
  border-radius: 9px;
  color: #a63046;
  background: #fff6f7;
  font-size: 12px;
  overflow-wrap: anywhere;
}
.signin-error svg,
.signin-notice svg {
  flex: none;
  width: 16px;
  height: 16px;
  margin-top: 1px;
}
.signin-notice {
  margin-top: 20px;
  color: #8f651f;
  background: #fffbf0;
  border-color: #f4e6c8;
}
.signin-field-error {
  color: #a63046;
  font-size: 12px;
}
.signin-meta {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: #738198;
  font-size: 11px;
}
.signin-meta svg {
  width: 13px;
  height: 13px;
}
.signin-loading {
  animation: signin-spin 0.9s linear infinite;
}
.signin-feedback-enter-active,
.signin-feedback-leave-active {
  transition:
    opacity 0.16s,
    transform 0.16s;
}
.signin-feedback-enter-from,
.signin-feedback-leave-to {
  opacity: 0;
  transform: translateY(-3px);
}
@keyframes signin-spin {
  to {
    transform: rotate(1turn);
  }
}
/* 窄屏收起插画，品牌与返回入口共享顶部空间，表单仍在正常文档流内。 */
@media (max-width: 880px) {
  .admin-signin {
    grid-template-columns: minmax(0, 1fr);
  }
  .admin-signin > :deep(.login-artwork) {
    display: none;
  }
  .signin-wordmark {
    top: 30px;
    left: 32px;
    color: var(--ink);
  }
  .signin-mark {
    border-color: #d9e6f6;
    background: #eff6ff;
    color: var(--blue);
  }
  .signin-brand-label {
    border-color: var(--line);
    color: #738198;
  }
  .signin-main {
    padding: 26px 32px;
  }
}
@media (max-width: 540px) {
  .signin-wordmark {
    top: 24px;
    left: 24px;
    font-size: 18px;
  }
  .signin-brand-label {
    display: none;
  }
  .signin-main {
    padding: 22px 24px 24px;
  }
  .signin-title h1 {
    font-size: 28px;
  }
  .signin-input input {
    font-size: 16px;
  }
  .signin-back {
    padding-inline: 10px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .signin-loading {
    animation: none;
  }
  .signin-back,
  .signin-input,
  .signin-feedback-enter-active,
  .signin-feedback-leave-active {
    transition: none;
  }
}
</style>
