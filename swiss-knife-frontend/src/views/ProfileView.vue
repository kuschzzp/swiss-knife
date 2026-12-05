<script setup lang="ts">
/** 用户资料与账户安全只针对当前会话；成功后同步全站头像，失败保留表单。 */
import { reactive, ref } from 'vue'
import { useStudio } from '../studio'
import { api } from '../api'
import type { Session } from '../domain/types'
import { toastError, toastSuccess } from '../shared/toasts'
import { validateRegistrationPassword } from '../features/auth/registration'
import PasswordInput from '../components/PasswordInput.vue'
import { fieldRule } from '../shared/form'
import type { StudioFormHandle } from '../shared/form'
import UserAvatar from '../components/UserAvatar.vue'
const studio = useStudio(),
  { session, ready } = studio
const input = ref<HTMLInputElement>(),
  busy = ref(false),
  passwordBusy = ref(false)
const passwords = reactive({ current: '', next: '', confirm: '' })
const passwordForm = ref<StudioFormHandle>()
const passwordRules = {
  current: fieldRule((value) => (value ? '' : '请输入当前密码。')),
  next: fieldRule(
    () => validateRegistrationPassword(passwords.next, passwords.next)?.message ?? '',
  ),
  confirm: fieldRule(
    () => validateRegistrationPassword(passwords.next, passwords.confirm)?.message ?? '',
  ),
}
function selectAvatar(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (file) void avatar(file)
}
async function avatar(file: File | null) {
  if (busy.value) return
  if (
    file &&
    (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024)
  ) {
    toastError('请上传不超过 5 MB 的 JPEG、PNG 或 WebP 头像。')
    return
  }
  busy.value = true
  const identity = studio.identityVersion()
  try {
    const data = file ? new FormData() : undefined
    if (file) data!.append('image', file)
    const value = await api<Session>('profile/avatar/', data, 'json', file ? 'POST' : 'DELETE')
    if (identity === studio.identityVersion()) {
      session.value = value
      toastSuccess('头像已更新。')
    }
  } catch (cause) {
    studio.handleUnauthorized(cause)
    toastError((cause as Error).message)
  } finally {
    busy.value = false
    if (input.value) input.value.value = ''
  }
}
async function password() {
  if (passwordBusy.value) return
  if (!(await passwordForm.value?.validate())) return
  if (passwordBusy.value) return
  passwordBusy.value = true
  const identity = studio.identityVersion()
  try {
    const value = await api<Session>('profile/password/', {
      current_password: passwords.current,
      new_password: passwords.next,
      password_confirmation: passwords.confirm,
    })
    if (identity === studio.identityVersion()) {
      session.value = value
      passwords.current = passwords.next = passwords.confirm = ''
      toastSuccess('密码已修改，其他设备需重新登录。')
    }
  } catch (cause) {
    studio.handleUnauthorized(cause)
    toastError((cause as Error).message)
  } finally {
    passwordBusy.value = false
  }
}
</script>
<template>
  <section class="profile-page page-section" aria-label="个人中心">
    <header class="profile-heading">
      <h1>个人中心</h1>
      <p>管理你的头像与账户安全。</p>
    </header>
    <p v-if="!ready" role="status">正在读取账号…</p>
    <ElButton v-else-if="!session.user" type="primary" @click="studio.requireAccount">
      登录后管理个人资料
    </ElButton>
    <template v-else>
      <section class="profile-panel">
        <h2>个人资料</h2>
        <div class="profile-avatar">
          <UserAvatar :src="session.user.avatar_url" :size="88" />
          <div>
            <p>{{ session.user.username }}</p>
            <div class="button-row">
              <ElButton :loading="busy" @click="input?.click()">
                {{ busy ? '正在更新…' : '上传头像' }}</ElButton><ElButton
                v-if="session.user.avatar_url"
                text
                :disabled="busy"
                @click="avatar(null)"
              >
                恢复默认
              </ElButton>
            </div>
            <small>静态 JPEG / PNG / WebP，最大 5 MB</small>
          </div>
        </div>
        <input
          ref="input"
          class="file-input"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          aria-label="选择头像"
          @change="selectAvatar"
        />
      </section>
      <StudioForm
        ref="passwordForm"
        class="profile-panel"
        :model="passwords"
        :rules="passwordRules"
        @submit="password"
      >
        <h2>修改密码</h2>
        <ElFormItem prop="current"
          ><PasswordInput
            v-model="passwords.current"
            label="当前密码"
            autocomplete="current-password"
            :disabled="passwordBusy" /></ElFormItem
        ><ElFormItem prop="next"
          ><PasswordInput
            v-model="passwords.next"
            label="新密码"
            :disabled="passwordBusy" /></ElFormItem
        ><ElFormItem prop="confirm"
          ><PasswordInput v-model="passwords.confirm" label="确认新密码" :disabled="passwordBusy"
        /></ElFormItem>
        <div class="button-row">
          <ElButton type="primary" native-type="submit" :loading="passwordBusy">
            {{ passwordBusy ? '正在修改…' : '修改密码' }}</ElButton><span class="muted"
            >修改后其他设备需重新登录</span
          >
        </div>
      </StudioForm>
    </template>
  </section>
</template>
<style scoped>
.profile-page {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
  max-width: 1100px;
}
.profile-panel {
  align-self: start;
  display: grid;
  gap: 22px;
  padding: 28px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: #fff;
}
.profile-heading {
  grid-column: 1 / -1;
}
.profile-heading p {
  margin-top: 8px;
  color: var(--muted);
}
.profile-panel h2 {
  font-size: 17px;
}
.profile-avatar {
  display: flex;
  gap: 22px;
  align-items: center;
}
.profile-avatar p {
  margin-bottom: 12px;
  font-weight: 600;
}
.profile-avatar small {
  display: block;
  margin-top: 12px;
  color: var(--muted);
}
.profile-panel .button-row > span {
  font-size: 12px;
}
@media (max-width: 900px) {
  .profile-page {
    grid-template-columns: minmax(0, 1fr);
  }
  .profile-panel {
    padding: 20px;
  }
  .profile-avatar {
    gap: 14px;
  }
}
</style>
