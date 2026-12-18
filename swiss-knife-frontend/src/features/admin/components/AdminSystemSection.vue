<script setup lang="ts">
import { computed, onMounted, onScopeDispose, reactive, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { adminApi } from '../service'
import { useStudio } from '../../../studio'
import { fieldRule, integerError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import { toastSuccess } from '../../../shared/toasts'
import { IconDatabase, IconShieldCheck } from '@tabler/icons-vue'

interface SystemConfig {
  image_retention_days: number
  login_captcha_enabled: boolean
  register_captcha_enabled: boolean
  version: number
}
const studio = useStudio()
const config = ref<SystemConfig | null>(null)
const draft = reactive({
  image_retention_days: 7,
  login_captcha_enabled: true,
  register_captcha_enabled: true,
})
const fields = [
  'image_retention_days',
  'login_captcha_enabled',
  'register_captcha_enabled',
] as const
function resetDraft() {
  if (config.value)
    Object.assign(draft, Object.fromEntries(fields.map((key) => [key, config.value![key]])))
}
const form = ref<StudioFormHandle>()
const loading = ref(false),
  busy = ref(false),
  error = ref('')
const changed = computed(
  () => config.value && fields.some((key) => draft[key] !== config.value![key]),
)
const rules = {
  image_retention_days: fieldRule((value) => integerError(value, '图片保留天数', 1, 365)),
}
let active = true
onScopeDispose(() => {
  active = false
})
async function load() {
  if (loading.value || busy.value) return
  loading.value = true
  error.value = ''
  const identity = studio.identityVersion()
  try {
    const result = await adminApi<SystemConfig>('system/')
    if (active && identity === studio.identityVersion()) {
      config.value = result
      resetDraft()
    }
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      error.value = (cause as Error).message
    }
  } finally {
    if (active) loading.value = false
  }
}
async function save() {
  if (busy.value || !config.value || !changed.value || !(await form.value?.validate())) return
  if (busy.value) return
  busy.value = true
  error.value = ''
  const identity = studio.identityVersion()
  try {
    const result = await adminApi<SystemConfig>('system/', 'PUT', {
      ...draft,
      expected_version: config.value.version,
    })
    if (active && identity === studio.identityVersion()) {
      config.value = result
      resetDraft()
      studio.session.value.settings = { ...draft }
      toastSuccess('系统配置已保存。')
    }
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      error.value = (cause as Error).message
    }
  } finally {
    if (active) busy.value = false
  }
}
async function confirmLeaving() {
  if (!changed.value || !studio.session.value.user?.is_superuser) return true
  if (busy.value) return false
  try {
    await ElMessageBox.confirm('系统配置有未保存修改，离开后将放弃这些内容。', '放弃未保存修改？', {
      confirmButtonText: '放弃并离开',
      cancelButtonText: '继续编辑',
      type: 'warning',
      closeOnClickModal: false,
    })
    return true
  } catch {
    return false
  }
}
onBeforeRouteLeave(confirmLeaving)
onBeforeRouteUpdate((to, from) => (to.query.tab !== from.query.tab ? confirmLeaving() : true))
onMounted(load)
</script>

<template>
  <section class="admin-system-settings">
    <header class="system-heading">
      <h2>系统设置</h2>
      <ElTag v-if="changed" type="warning">有未保存修改</ElTag>
    </header>
    <ElAlert v-if="error" :title="error" type="error" :closable="false" show-icon>
      <ElButton :disabled="busy || loading" @click="load">重新加载配置</ElButton>
    </ElAlert>
    <p v-if="loading" role="status">正在读取系统配置…</p>
    <StudioForm
      v-if="config"
      ref="form"
      :model="draft"
      :rules="rules"
      :disabled="busy || loading"
      @submit="save"
    >
      <section class="system-group admin-panel" aria-labelledby="storage-settings-title">
        <header class="system-group-heading">
          <IconDatabase />
          <h2 id="storage-settings-title">存储与清理</h2>
        </header>
        <div class="system-group-body">
          <ElFormItem label="生成图片与记录保留天数" prop="image_retention_days">
            <div class="system-retention-input">
              <ElInputNumber
                v-model="draft.image_retention_days"
                :min="1"
                :max="365"
                :step="1"
                :precision="0"
                controls-position="right"
                aria-describedby="retention-help"
              />
              <span>天</span>
            </div>
            <p id="retention-help" class="admin-help">
              默认 7 天，可设置 1–365
              天。从任务结束时开始计算，到期后自动清理生成图片、临时参考图及记录。
            </p>
          </ElFormItem>
          <p class="system-note">
            新保留时间用于之后结束的任务。公共模板、个人素材和创作配方长期保留。
          </p>
        </div>
      </section>
      <section class="system-group admin-panel" aria-labelledby="auth-settings-title">
        <header class="system-group-heading">
          <IconShieldCheck />
          <h2 id="auth-settings-title">登录与注册</h2>
        </header>
        <div class="system-switch-row">
          <div>
            <label id="login-captcha-label" for="login-captcha-switch">登录验证码</label>
            <p id="login-captcha-help">开启后，用户登录和管理员登录均需填写验证码。</p>
          </div>
          <ElSwitch
            id="login-captcha-switch"
            v-model="draft.login_captcha_enabled"
            aria-labelledby="login-captcha-label"
            aria-describedby="login-captcha-help"
            inline-prompt
            active-text="开"
            inactive-text="关"
          />
        </div>
        <div class="system-switch-row">
          <div>
            <label id="register-captcha-label" for="register-captcha-switch">注册验证码</label>
            <p id="register-captcha-help">开启后，新账号注册需要填写验证码。</p>
          </div>
          <ElSwitch
            id="register-captcha-switch"
            v-model="draft.register_captcha_enabled"
            aria-labelledby="register-captcha-label"
            aria-describedby="register-captcha-help"
            inline-prompt
            active-text="开"
            inactive-text="关"
          />
        </div>
      </section>
      <div class="admin-system-actions">
        <span role="status">{{ changed ? '修改尚未保存' : '配置已同步' }} · 保存后立即生效</span>
        <ElButton :disabled="!changed || busy || loading" @click="resetDraft">放弃修改</ElButton>
        <ElButton
          type="primary"
          :disabled="!changed || loading"
          :loading="busy"
          native-type="submit"
          >保存配置</ElButton
        >
      </div>
    </StudioForm>
  </section>
</template>

<style scoped>
.admin-system-settings {
  display: grid;
  gap: 20px;
  max-width: 1000px;
}
.admin-system-settings .studio-form {
  display: grid;
  gap: 20px;
}
.admin-system-settings .el-form-item {
  margin-bottom: 0;
}
.admin-system-settings .admin-help {
  width: 100%;
  margin-top: 10px;
}
.admin-system-actions {
  display: flex;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.system-heading,
.system-group-heading {
  display: flex;
  align-items: center;
  gap: 14px;
}
.system-heading {
  justify-content: space-between;
  flex-wrap: wrap;
}
.system-heading h2 {
  font-size: 22px;
}
.system-switch-row p {
  color: var(--admin-muted);
  font-size: 13px;
  margin-top: 5px;
  line-height: 1.7;
}
.system-group {
  overflow: hidden;
}
.system-group-heading {
  padding: 21px 24px;
  border-bottom: 1px solid var(--admin-line);
  background: #fcfdfd;
}
.system-group-heading > svg {
  width: 22px;
  height: 22px;
  color: var(--admin-accent);
}
.system-group-body {
  padding: 24px;
}
.system-retention-input {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
}
.system-note {
  padding-top: 16px;
  margin-top: 18px !important;
  border-top: 1px solid var(--admin-line);
  color: var(--admin-muted);
  font-size: 13px;
  line-height: 1.8;
}
.system-switch-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 24px;
  padding: 22px 24px;
}
.system-switch-row + .system-switch-row {
  border-top: 1px solid var(--admin-line);
}
.system-switch-row label {
  font-weight: 550;
}
.system-switch-row .el-switch {
  flex-shrink: 0;
}
.admin-system-actions > span {
  margin-right: auto;
  color: var(--admin-muted);
  font-size: 12px;
}
@media (max-width: 600px) {
  .system-group-heading,
  .system-group-body,
  .system-switch-row {
    padding: 18px 16px;
  }
  .system-switch-row {
    gap: 16px;
  }
  .admin-system-actions > span {
    width: 100%;
    margin-bottom: 4px;
  }
}
</style>
