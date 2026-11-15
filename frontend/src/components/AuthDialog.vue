<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { IconAperture, IconArrowRight, IconEye, IconEyeOff, IconLoader2, IconLock, IconUser, IconX } from '@tabler/icons-vue'
import { useStudio } from '../studio'

const { authMode, authenticate } = useStudio()
const dialog = ref<HTMLDialogElement | null>(null)
const usernameInput = ref<HTMLInputElement | null>(null)
const passwordInput = ref<HTMLInputElement | null>(null)
const username = ref('')
const password = ref('')
const showPassword = ref(false)
const invalidField = ref<'username' | 'password' | null>(null)
const error = ref('')
const busy = ref(false)
let trigger: HTMLElement | null = null

function clearError() {
  error.value = ''
  invalidField.value = null
}

watch(authMode, async (mode, previous) => {
  clearError()
  password.value = ''
  showPassword.value = false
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
  } else if (mode !== previous) {
    usernameInput.value?.focus()
  }
})

function close() {
  if (!busy.value) authMode.value = null
}

async function submit() {
  if (!authMode.value || busy.value) return
  clearError()
  if (!username.value.trim()) {
    error.value = '请输入用户名。'
    invalidField.value = 'username'
    usernameInput.value?.focus()
    return
  }
  if (!password.value || (authMode.value === 'register' && password.value.length < 8)) {
    error.value = authMode.value === 'register' ? '请设置至少 8 个字符的密码。' : '请输入密码。'
    invalidField.value = 'password'
    passwordInput.value?.focus()
    return
  }
  busy.value = true
  try {
    await authenticate(authMode.value, username.value.trim(), password.value)
  } catch (cause) {
    error.value = (cause as Error).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="modal auth-modal" aria-labelledby="auth-title" @cancel.prevent="close" @click.self="close">
    <div class="auth-layout">
      <form class="modal-content" :aria-busy="busy" novalidate @submit.prevent="submit">
        <div class="auth-heading-brand"><span class="brand-icon"><IconAperture /></span>折光</div>
        <div class="modal-top">
          <h2 id="auth-title">{{ authMode === 'register' ? '创建账号' : '登录折光' }}</h2>
          <button class="icon-button boxed" type="button" aria-label="关闭" :disabled="busy" @click="close"><IconX aria-hidden="true" /></button>
        </div>
        <p class="auth-description">{{ authMode === 'register' ? '创建账号，开始你的第一幅作品。' : '欢迎回来，继续你的创作。' }}</p>
        <div class="segmented-control auth-tabs" role="group" aria-label="账号操作">
          <button type="button" :aria-pressed="authMode === 'login'" :disabled="busy" @click="authMode = 'login'">登录</button>
          <button type="button" :aria-pressed="authMode === 'register'" :disabled="busy" @click="authMode = 'register'">注册</button>
        </div>
        <div class="field-stack">
          <label for="auth-username">用户名</label>
          <div class="auth-input" :class="{ 'has-error': invalidField === 'username' }">
            <IconUser aria-hidden="true" />
            <input id="auth-username" ref="usernameInput" v-model="username" name="username" required maxlength="150"
              placeholder="输入用户名" autocomplete="username" spellcheck="false" :readonly="busy"
              :aria-invalid="invalidField === 'username'" :aria-describedby="invalidField === 'username' ? 'auth-error' : undefined" @input="clearError">
          </div>
        </div>
        <div class="field-stack">
          <label for="auth-password">密码</label>
          <div class="auth-input" :class="{ 'has-error': invalidField === 'password' }">
            <IconLock aria-hidden="true" />
            <input id="auth-password" ref="passwordInput" v-model="password" name="password" :type="showPassword ? 'text' : 'password'"
              required maxlength="256" :placeholder="authMode === 'register' ? '至少 8 个字符' : '输入密码'"
              :autocomplete="authMode === 'register' ? 'new-password' : 'current-password'" :readonly="busy"
              :aria-invalid="invalidField === 'password'" :aria-describedby="invalidField === 'password' ? 'auth-error' : undefined" @input="clearError">
            <button class="icon-button" type="button" :aria-label="showPassword ? '隐藏密码' : '显示密码'" :aria-pressed="showPassword"
              @click="showPassword = !showPassword">
              <component :is="showPassword ? IconEyeOff : IconEye" aria-hidden="true" />
            </button>
          </div>
        </div>
        <p v-if="error" id="auth-error" class="inline-message error" role="alert">{{ error }}</p>
        <button class="button primary auth-submit" type="submit" :disabled="busy">
          {{ busy ? '正在提交…' : authMode === 'register' ? '创建账号' : '登录' }}
          <IconLoader2 v-if="busy" class="spinner" aria-hidden="true" />
          <IconArrowRight v-else aria-hidden="true" />
        </button>
      </form>
    </div>
  </dialog>
</template>
