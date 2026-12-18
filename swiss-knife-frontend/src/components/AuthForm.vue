<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/** 共享凭据表单；用途决定验证码接口，管理权限仍由服务端和页面边界判断。 */
import { computed, nextTick, ref, watch } from 'vue'
import { IconArrowRight, IconEye, IconEyeOff, IconLoader2, IconRefresh } from '@tabler/icons-vue'
import { useStudio } from '../studio'
import { fieldRule, textError } from '../shared/form'
import type { StudioFormHandle } from '../shared/form'
import { validateRegistrationPassword } from '../features/auth/registration'
import { useAuthCaptcha, type CaptchaPurpose } from '../features/auth/useAuthCaptcha'
import '../styles/auth.css'

const props = withDefaults(defineProps<{ mode: CaptchaPurpose; active?: boolean }>(), {
  active: true,
})
const emit = defineEmits<{ success: []; busy: [value: boolean] }>()
const { authenticate, session, refreshSession } = useStudio()
const isRegister = computed(() => props.mode === 'register')
const captchaEnabled = computed(() =>
  isRegister.value
    ? session.value.settings?.register_captcha_enabled !== false
    : session.value.settings?.login_captcha_enabled !== false,
)
const prefix = computed(() => (props.mode === 'admin/login' ? 'admin-auth' : 'account-auth'))
const username = ref('')
const password = ref('')
const confirmation = ref('')
const showPassword = ref(false)
const showConfirmation = ref(false)
const busy = ref(false)
const error = ref('')
type Field = 'username' | 'password' | 'confirmation' | 'captcha'
const invalid = ref<Field | null>(null)
type Focusable = { focus: () => void }
const usernameInput = ref<Focusable | null>(null)
const passwordInput = ref<Focusable | null>(null)
const confirmationInput = ref<Focusable | null>(null)
const captchaInput = ref<Focusable | null>(null)
const form = ref<StudioFormHandle>()
const formModel = computed(() => ({
  username: username.value,
  password: password.value,
  confirmation: confirmation.value,
  captcha: captchaAnswer.value,
}))
const rules = computed(() => ({
  username: fieldRule((value) =>
    textError(value, props.mode === 'admin/login' ? '管理员账号' : '账号', 150),
  ),
  password: fieldRule(() =>
    !password.value
      ? '请输入密码。'
      : isRegister.value
        ? (validateRegistrationPassword(password.value, password.value)?.message ?? '')
        : '',
  ),
  confirmation: fieldRule(() =>
    isRegister.value
      ? (validateRegistrationPassword(password.value, confirmation.value)?.message ?? '')
      : '',
  ),
  captcha: fieldRule((value) =>
    captchaEnabled.value ? textError(value, '图片中的五位验证码', 5) : '',
  ),
}))
const { captcha, captchaAnswer, captchaLoading, captchaError, refreshCaptcha } = useAuthCaptcha(
  computed(() => (props.active && captchaEnabled.value ? props.mode : null)),
)

function clearFeedback() {
  error.value = ''
  invalid.value = null
}
watch(busy, (value) => emit('busy', value))
watch(
  () => props.mode,
  () => {
    clearFeedback()
    form.value?.clearValidate()
    password.value = ''
    confirmation.value = ''
    showPassword.value = false
    showConfirmation.value = false
  },
)
async function fail(field: Field, message: string) {
  invalid.value = field
  error.value = message
  await nextTick()
  const fields = {
    username: usernameInput,
    password: passwordInput,
    confirmation: confirmationInput,
    captcha: captchaInput,
  }
  fields[field].value?.focus()
}
async function submit() {
  if (busy.value || captchaLoading.value || !props.active) return
  clearFeedback()
  if (!(await form.value?.validate())) return
  if (busy.value) return
  if (
    captchaEnabled.value &&
    (!captcha.value || Date.parse(captcha.value.expires_at) <= Date.now())
  ) {
    await refreshCaptcha()
    return fail('captcha', '验证码已失效，请填写刷新后的验证码。')
  }
  const mode = props.mode
  busy.value = true
  try {
    await authenticate(mode, username.value.trim(), password.value, {
      ...(captchaEnabled.value && captcha.value
        ? {
            captcha_id: captcha.value.id,
            captcha_answer: captchaAnswer.value.trim(),
          }
        : {}),
      ...(mode === 'register' ? { password_confirmation: confirmation.value } : {}),
    })
    password.value = ''
    confirmation.value = ''
    showPassword.value = false
    showConfirmation.value = false
    emit('success')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '暂时无法登录，请重试。'
    // 服务端可能已消费挑战；保留凭据，仅刷新验证码，旧模式响应不应干扰新表单。
    if (props.active && props.mode === mode) {
      // 管理员可能已切换开关；重新读取公开设置后再决定是否刷新挑战。
      try {
        await refreshSession()
      } catch {
        /* 保留原提交错误，允许重试。 */
      }
      if (captchaEnabled.value) {
        await refreshCaptcha()
        invalid.value = 'captcha'
        await nextTick()
        captchaInput.value?.focus()
      }
    }
  } finally {
    busy.value = false
  }
}

useErrorToast(captchaError)
useErrorToast(error)
</script>

<template>
  <StudioForm
    ref="form"
    :model="formModel"
    :rules="rules"
    class="yimo-auth-form"
    :aria-busy="busy"
    @submit="submit"
  >
    <ElFormItem class="yimo-auth-field" prop="username">
      <label :for="`${prefix}-username`">{{
        mode === 'admin/login' ? '管理员账号' : '账号'
      }}</label>
      <div class="yimo-auth-input" :class="{ 'is-invalid': invalid === 'username' }">
        <ElInput
          :id="`${prefix}-username`"
          ref="usernameInput"
          v-model="username"
          name="username"
          required
          maxlength="150"
          :placeholder="mode === 'admin/login' ? '请输入管理员账号' : '请输入账号'"
          autocomplete="username"
          autocapitalize="none"
          :spellcheck="false"
          :readonly="busy"
          :aria-invalid="invalid === 'username'"
          @input="clearFeedback"
        />
      </div>
    </ElFormItem>
    <ElFormItem class="yimo-auth-field" prop="password">
      <label :for="`${prefix}-password`">密码</label>
      <div class="yimo-auth-input" :class="{ 'is-invalid': invalid === 'password' }">
        <ElInput
          :id="`${prefix}-password`"
          ref="passwordInput"
          v-model="password"
          name="password"
          :type="showPassword ? 'text' : 'password'"
          required
          maxlength="256"
          :placeholder="isRegister ? '设置密码，至少 8 个字符' : '请输入密码'"
          :autocomplete="isRegister ? 'new-password' : 'current-password'"
          :readonly="busy"
          :aria-invalid="invalid === 'password'"
          @input="clearFeedback"
        >
          <template #suffix
            ><ElButton
              link
              class="studio-action yimo-auth-toggle"
              :aria-label="showPassword ? '隐藏密码' : '显示密码'"
              :aria-controls="`${prefix}-password`"
              :aria-pressed="showPassword"
              :disabled="busy"
              @click="showPassword = !showPassword"
            >
              <component :is="showPassword ? IconEyeOff : IconEye" aria-hidden="true" /></ElButton
          ></template>
        </ElInput>
      </div>
    </ElFormItem>
    <ElFormItem v-if="isRegister" class="yimo-auth-field" prop="confirmation">
      <label :for="`${prefix}-confirmation`">确认密码</label>
      <div class="yimo-auth-input" :class="{ 'is-invalid': invalid === 'confirmation' }">
        <ElInput
          :id="`${prefix}-confirmation`"
          ref="confirmationInput"
          v-model="confirmation"
          name="password_confirmation"
          :type="showConfirmation ? 'text' : 'password'"
          required
          maxlength="256"
          placeholder="请再次输入密码"
          autocomplete="new-password"
          :readonly="busy"
          :aria-invalid="invalid === 'confirmation'"
          @input="clearFeedback"
        >
          <template #suffix
            ><ElButton
              link
              class="studio-action yimo-auth-toggle"
              :aria-label="showConfirmation ? '隐藏确认密码' : '显示确认密码'"
              :aria-controls="`${prefix}-confirmation`"
              :aria-pressed="showConfirmation"
              :disabled="busy"
              @click="showConfirmation = !showConfirmation"
            >
              <component
                :is="showConfirmation ? IconEyeOff : IconEye"
                aria-hidden="true" /></ElButton
          ></template>
        </ElInput>
      </div>
    </ElFormItem>
    <ElFormItem v-if="captchaEnabled" class="yimo-auth-field" prop="captcha">
      <label :for="`${prefix}-captcha`">图形验证码</label>
      <div class="yimo-auth-captcha-row">
        <div class="yimo-auth-input" :class="{ 'is-invalid': invalid === 'captcha' }">
          <ElInput
            :id="`${prefix}-captcha`"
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
            :aria-invalid="invalid === 'captcha'"
            :aria-describedby="`${prefix}-captcha-help`"
            @input="clearFeedback"
          />
        </div>
        <ElButton
          link
          class="studio-action yimo-auth-captcha-image"
          :disabled="busy || captchaLoading"
          aria-label="刷新图形验证码"
          @click="refreshCaptcha"
        >
          <img v-if="captcha" :src="captcha.image" alt="五位图形验证码" width="220" height="76" />
          <IconLoader2
            v-else-if="captchaLoading"
            class="yimo-auth-spinner"
            aria-hidden="true"
          /><span v-else>点击重试</span>
        </ElButton>
      </div>
      <div :id="`${prefix}-captcha-help`" class="yimo-auth-captcha-help">
        <span>{{
          captchaLoading ? '正在加载验证码…' : '不区分大小写，三分钟内有效'
        }}</span><ElButton
          link
          class="studio-action"
          :disabled="busy || captchaLoading"
          @click="refreshCaptcha"
        >
          <IconRefresh aria-hidden="true" />换一张
        </ElButton>
      </div>
    </ElFormItem>

    <ElButton
      class="yimo-auth-submit"
      type="primary"
      native-type="submit"
      :loading="busy"
      :disabled="busy || (captchaEnabled && (captchaLoading || !captcha)) || !active"
    >
      <span>{{
        busy
          ? '正在提交…'
          : isRegister
            ? '免费注册'
            : mode === 'admin/login'
              ? '登录管理台'
              : '登录'
      }}</span><IconArrowRight v-if="!busy" aria-hidden="true" />
    </ElButton>
  </StudioForm>
</template>
