<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  IconAlertCircle, IconAperture, IconArrowLeft, IconArrowRight, IconEye, IconEyeOff,
  IconLoader2, IconLock, IconShieldLock, IconUser,
} from '@tabler/icons-vue'
import { useStudio } from '../studio'

const AdminView = defineAsyncComponent(() => import('./AdminView.vue'))
const route = useRoute()
const router = useRouter()
const { session, ready, sessionError, initialize, authenticate } = useStudio()
const authorized = computed(() => ready.value && !sessionError.value && session.value.user?.is_superuser)
const username = ref('')
const password = ref('')
const usernameInput = ref<HTMLInputElement | null>(null)
const passwordInput = ref<HTMLInputElement | null>(null)
const showPassword = ref(false)
const busy = ref(false)
const error = ref('')
const invalid = ref<'username' | 'password' | null>(null)
const usernameError = computed(() => invalid.value === 'username' ? '请输入管理员账号。' : '')
const passwordError = computed(() => invalid.value === 'password' ? '请输入密码。' : '')

watch([() => route.name, ready, authorized], ([name, connected, allowed]) => {
  if (!connected) return
  const query = { tab: route.query.tab }
  if (name === 'admin' && !allowed) void router.replace({ name: 'admin-login', query })
  if (name === 'admin-login' && allowed) void router.replace({ name: 'admin', query })
}, { immediate: true })

function clearFeedback() {
  error.value = ''
  invalid.value = null
}

async function submit() {
  if (busy.value || !ready.value) return
  clearFeedback()
  if (sessionError.value) {
    await initialize()
    return
  }
  if (!username.value.trim() || !password.value) {
    invalid.value = username.value.trim() ? 'password' : 'username'
    await nextTick()
    const input = invalid.value === 'username' ? usernameInput.value : passwordInput.value
    input?.focus()
    return
  }

  busy.value = true
  try {
    await authenticate('admin/login', username.value.trim(), password.value)
    username.value = ''
    password.value = ''
    showPassword.value = false
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '登录失败，请重试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <AdminView v-if="authorized && route.name === 'admin'" />
  <div v-else class="admin-signin">
    <header class="signin-header">
      <div class="signin-wordmark">
        <span class="signin-mark"><IconAperture aria-hidden="true" /></span>
        <strong>折光</strong>
        <span class="signin-brand-label">管理台</span>
      </div>
      <RouterLink :to="{ name: 'workspace' }" class="signin-back">
        <IconArrowLeft aria-hidden="true" /> 返回创作台
      </RouterLink>
    </header>

    <div class="signin-frame">
      <main class="signin-main" aria-labelledby="admin-login-title">
        <div class="signin-panel">
          <div class="signin-title">
            <span><IconShieldLock aria-hidden="true" /></span>
            <h1 id="admin-login-title">管理员登录</h1>
          </div>
          <p class="signin-description">登录以管理渠道、模板与生成任务。</p>
          <p v-if="session.user && !session.user.is_superuser" class="signin-notice" role="status">
            <IconAlertCircle aria-hidden="true" /> 当前账号没有管理权限。
          </p>

          <form class="signin-form" :aria-busy="busy || !ready" novalidate @submit.prevent="submit">
            <div class="signin-field">
              <label for="admin-username">管理员账号</label>
              <div class="signin-input" :class="{ invalid: usernameError }">
                <IconUser aria-hidden="true" />
                <input id="admin-username" ref="usernameInput" v-model.trim="username" name="username"
                  placeholder="请输入管理员账号" required maxlength="150" autocomplete="username" autocapitalize="none"
                  spellcheck="false" :readonly="busy" :aria-invalid="!!usernameError"
                  :aria-describedby="usernameError ? 'admin-username-error' : undefined" @input="clearFeedback">
              </div>
              <p v-if="usernameError" id="admin-username-error" class="signin-field-error">{{ usernameError }}</p>
            </div>
            <div class="signin-field">
              <label for="admin-password">密码</label>
              <div class="signin-input" :class="{ invalid: passwordError }">
                <IconLock aria-hidden="true" />
                <input id="admin-password" ref="passwordInput" v-model="password" name="password"
                  :type="showPassword ? 'text' : 'password'" placeholder="请输入密码" required maxlength="256"
                  autocomplete="current-password" :readonly="busy" :aria-invalid="!!passwordError"
                  :aria-describedby="passwordError ? 'admin-password-error' : undefined" @input="clearFeedback">
                <button class="signin-toggle" type="button" :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                  aria-controls="admin-password" @click="showPassword = !showPassword">
                  <component :is="showPassword ? IconEyeOff : IconEye" aria-hidden="true" />
                </button>
              </div>
              <p v-if="passwordError" id="admin-password-error" class="signin-field-error">{{ passwordError }}</p>
            </div>
            <Transition name="signin-feedback">
              <p v-if="error || sessionError" class="signin-error" role="alert">
                <IconAlertCircle aria-hidden="true" /> {{ error || sessionError }}
              </p>
            </Transition>
            <button class="signin-submit button primary" type="submit" :disabled="!ready || busy">
              <span>{{ !ready ? '正在连接…' : busy ? '正在登录…' : sessionError ? '重新连接' : '登录管理台' }}</span>
              <IconLoader2 v-if="!ready || busy" class="signin-loading" aria-hidden="true" />
              <IconArrowRight v-else aria-hidden="true" />
            </button>
          </form>
        </div>
      </main>
    </div>
  </div>
</template>

<style scoped>
.admin-signin { min-height: 100dvh; display: grid; grid-template-rows: auto 1fr; padding: 0 32px 48px; color: var(--ink); background: radial-gradient(ellipse at 20% 0%, #f0f7ff, transparent 45%), radial-gradient(ellipse at 80% 0%, #f4f0fc, transparent 40%), #fafafa; }
.signin-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 76px; }
.signin-wordmark { display: inline-flex; align-items: center; gap: 9px; font-size: 18px; }
.signin-mark { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; color: #fff; background: conic-gradient(from 30deg, #5499ff, #a888ee, #ed9ac0, #6fcddc, #5499ff); }
.signin-mark svg { width: 21px; height: 21px; }
.signin-brand-label { padding-left: 12px; border-left: 1px solid var(--line); color: var(--muted); font-size: 12px; }
.signin-back { display: inline-flex; align-items: center; gap: 7px; min-height: 36px; padding: 8px 14px; border: 1px solid var(--line); border-radius: 99px; background: #fff; font-size: 12px; transition: background-color .16s, border-color .16s; }
.signin-back:hover { background: var(--panel); border-color: #d4d4d8; }
.signin-back svg { width: 14px; height: 14px; }
.signin-frame { width: min(100%, 444px); align-self: center; justify-self: center; margin: 24px auto; overflow: hidden; border: 1px solid var(--line); border-radius: 24px; background: #fff; box-shadow: 0 12px 48px rgb(24 24 27 / 4%); animation: signin-arrive .3s var(--motion-ease) both; }
.signin-main { padding: 40px; }
.signin-title { display: flex; flex-direction: column; align-items: flex-start; gap: 20px; }
.signin-title > span { display: grid; place-items: center; width: 44px; height: 44px; border: 1px solid var(--line); border-radius: 14px; color: var(--ink); background: #fafafa; }
.signin-title > span svg { width: 23px; height: 23px; stroke-width: 1.5; }
.signin-title h1 { font-size: 25px; font-weight: 650; letter-spacing: -.03em; }
.signin-description { margin-top: 10px; color: var(--muted); font-size: 13px; }
.signin-form { display: grid; gap: 20px; margin-top: 30px; }
.signin-field { display: grid; gap: 8px; }
.signin-field label { font-size: 13px; font-weight: 550; }
.signin-input { display: flex; align-items: center; gap: 9px; min-height: 46px; padding-left: 13px; border: 1px solid var(--line); border-radius: 12px; color: #a1a1aa; background: #fafafa; transition: border-color .16s, box-shadow .16s, background-color .16s; }
.signin-input:focus-within { border-color: var(--blue); background: #fff; box-shadow: 0 0 0 3px var(--blue-tint); }
.signin-input.invalid { border-color: #e05265; }
.signin-input input { width: 0; flex: 1; min-height: 44px; padding: 0 10px 0 0; border: 0; outline: 0; color: var(--ink); background: transparent; font-size: 14px; }
.signin-input input::placeholder { color: #a1a1aa; }
.signin-input svg { width: 17px; height: 17px; }
.signin-toggle { display: grid; place-items: center; flex: 0 0 44px; min-height: 42px; padding: 0; border: 0; border-radius: 10px; color: var(--muted); background: transparent; }
.signin-toggle:hover { color: var(--ink); background: #f4f4f5; }
.signin-toggle:focus-visible { outline-offset: -4px; }
.signin-submit { min-height: 44px; margin-top: 4px; justify-content: space-between; }
.signin-error, .signin-notice { display: flex; align-items: flex-start; gap: 8px; padding: 10px 12px; border: 1px solid #f2d0d4; border-radius: 12px; color: #a63046; background: #fff6f7; font-size: 12px; overflow-wrap: anywhere; }
.signin-notice { margin-top: 20px; color: #8f651f; background: #fffbf0; border-color: #f4e6c8; }
.signin-field-error { color: #a63046; font-size: 12px; }
.signin-loading { animation: signin-spin .9s linear infinite; }
.signin-feedback-enter-active, .signin-feedback-leave-active { transition: opacity .16s, transform .16s; }
.signin-feedback-enter-from, .signin-feedback-leave-to { opacity: 0; transform: translateY(-3px); }
@keyframes signin-arrive { from { opacity: 0; transform: translateY(10px); } }
@keyframes signin-spin { to { transform: rotate(1turn); } }
@media (max-width: 540px) { .admin-signin { padding: 0 16px 32px; } .signin-header { min-height: 64px; } .signin-main { padding: 32px 24px; } .signin-frame { margin-top: 30px; align-self: start; } .signin-input input { font-size: 16px; } .signin-back { padding-inline: 10px; } }
@media (prefers-reduced-motion: reduce) { .signin-frame, .signin-loading { animation: none; } .signin-back, .signin-input, .signin-feedback-enter-active, .signin-feedback-leave-active { transition: none; } }
</style>
