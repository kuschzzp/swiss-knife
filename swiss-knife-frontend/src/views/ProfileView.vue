<script setup lang="ts">
/** 用户资料与账户安全只针对当前会话；成功后同步全站头像，失败保留表单。 */
import { reactive, ref, watch } from 'vue'
import { useStudio } from '../studio'
import { api } from '../api'
import type { Session } from '../domain/types'
import { toastError, toastSuccess } from '../shared/toasts'
import { validateRegistrationPassword } from '../features/auth/registration'
import PasswordInput from '../components/PasswordInput.vue'
import { fieldRule } from '../shared/form'
import type { StudioFormHandle } from '../shared/form'
import UserAvatar from '../components/UserAvatar.vue'
import ProfileCredits from '../features/redemption/components/ProfileCredits.vue'
import '../styles/profile.css'
const studio = useStudio(),
  { session, ready } = studio
const input = ref<HTMLInputElement>(),
  busy = ref(false),
  passwordBusy = ref(false)
const passwords = reactive({ current: '', next: '', confirm: '' })
const tab = ref('credits')
watch(
  () => [session.value.user?.username, session.value.user?.must_change_password],
  () => {
    tab.value = session.value.user?.must_change_password ? 'settings' : 'credits'
    passwords.current = passwords.next = passwords.confirm = ''
  },
  { immediate: true },
)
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
      studio.applySession(value)
      toastSuccess('头像已更新。')
    }
  } catch (cause) {
    if (identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause)
      toastError((cause as Error).message)
    }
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
      const wasRequired = session.value.user?.must_change_password
      studio.applySession(value)
      passwords.current = passwords.next = passwords.confirm = ''
      toastSuccess('密码已修改，其他设备需重新登录。')
      if (wasRequired) void Promise.allSettled([studio.loadModels(), studio.loadRecent()])
    }
  } catch (cause) {
    if (identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause)
      toastError((cause as Error).message)
    }
  } finally {
    passwordBusy.value = false
  }
}
</script>
<template>
  <section class="profile-page page-section" aria-labelledby="profile-title">
    <p v-if="!ready" role="status">正在读取账号…</p>
    <ElButton v-else-if="!session.user" type="primary" @click="studio.requireAccount">
      登录后管理个人资料
    </ElButton>
    <template v-else>
      <header class="profile-heading">
        <UserAvatar :src="session.user.avatar_url" :size="64" />
        <div class="profile-heading-copy">
          <h1 id="profile-title">{{ session.user.username }}</h1>
          <p>个人中心 <span>·</span> {{ session.user.is_superuser ? '超级管理员' : '创作者' }}</p>
        </div>
        <RouterLink
          v-if="!session.user.must_change_password"
          :to="{ name: 'workspace' }"
          class="profile-return"
          >返回创作 →</RouterLink
        >
      </header>
      <ElAlert
        v-if="session.user.must_change_password"
        title="请先设置新密码"
        description="管理员已重置密码，请使用临时密码完成修改后继续使用。"
        type="warning"
        :closable="false"
        show-icon
      />
      <ElTabs v-model="tab" class="profile-tabs" aria-label="个人中心分区">
        <ElTabPane v-if="!session.user.must_change_password" label="额度与兑换" name="credits">
          <ElAlert
            v-if="session.user.is_superuser"
            title="管理员生图不限额"
            description="无需兑换额度，可直接前往创作台生成图片。"
            type="info"
            :closable="false"
            show-icon
          />
          <ProfileCredits v-else :key="session.user.username" />
        </ElTabPane>
        <ElTabPane label="账号设置" name="settings">
          <div class="profile-settings">
            <section v-if="!session.user.must_change_password" class="profile-panel">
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
              <h2>{{ session.user.must_change_password ? '设置新密码' : '修改密码' }}</h2>
              <ElFormItem prop="current"
                ><PasswordInput
                  v-model="passwords.current"
                  :label="session.user.must_change_password ? '管理员提供的临时密码' : '当前密码'"
                  autocomplete="current-password"
                  :disabled="passwordBusy" /></ElFormItem
              ><ElFormItem prop="next"
                ><PasswordInput
                  v-model="passwords.next"
                  label="新密码"
                  :disabled="passwordBusy" /></ElFormItem
              ><ElFormItem prop="confirm"
                ><PasswordInput
                  v-model="passwords.confirm"
                  label="确认新密码"
                  :disabled="passwordBusy"
              /></ElFormItem>
              <div class="button-row">
                <ElButton type="primary" native-type="submit" :loading="passwordBusy">
                  {{ passwordBusy ? '正在修改…' : '修改密码' }}</ElButton><span class="muted"
                  >修改后其他设备需重新登录</span
                >
              </div>
            </StudioForm>
          </div>
        </ElTabPane>
      </ElTabs>
    </template>
  </section>
</template>
