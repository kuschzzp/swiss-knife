<script setup lang="ts">
/** 用户列表直接发起的账号操作；结果不确定时禁止重试，临时密码仅保留在当前弹窗。 */
import { computed, onMounted, onScopeDispose, ref, useId } from 'vue'
import StudioDialog from '../../../components/StudioDialog.vue'
import { adminApi } from '../service'
import type { AdminUser, AdminUserDetail } from '../types'
import { useStudio } from '../../../studio'
import { ApiError } from '../../../api'
import { toastError, toastSuccess } from '../../../shared/toasts'

const props = defineProps<{ user: AdminUser; action: 'reset' | 'ban' | 'unban' }>()
const emit = defineEmits<{ close: []; changed: [] }>()
const studio = useStudio()
const fieldId = useId()
const detail = ref<AdminUserDetail | null>(null),
  visible = ref(false)
const loading = ref(false),
  busy = ref(false),
  loadError = ref(''),
  actionError = ref('')
const reason = ref(''),
  reasonError = ref(''),
  temporary = ref('')
const unknownResult = ref(false),
  needsRefresh = ref(false)
const title = computed(() =>
  props.action === 'reset' ? '重置账号密码' : props.action === 'ban' ? '封禁账号' : '解除封禁',
)
const alreadyApplied = computed(
  () =>
    detail.value &&
    props.action !== 'reset' &&
    detail.value.user.is_active === (props.action === 'unban'),
)
const canSubmit = computed(
  () =>
    visible.value &&
    !!detail.value &&
    !detail.value.user.is_superuser &&
    !loading.value &&
    !loadError.value &&
    !unknownResult.value &&
    !needsRefresh.value &&
    !alreadyApplied.value &&
    !temporary.value,
)
let active = true
onScopeDispose(() => {
  active = false
  temporary.value = ''
})
async function load() {
  if (loading.value || busy.value || unknownResult.value || temporary.value) return
  loading.value = true
  loadError.value = ''
  const identity = studio.identityVersion()
  try {
    const data = await adminApi<AdminUserDetail>(`users/${props.user.id}/`)
    if (!active || identity !== studio.identityVersion()) return
    detail.value = data
    actionError.value = ''
    needsRefresh.value = false
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      loadError.value = (cause as Error).message
    }
  } finally {
    if (active) loading.value = false
  }
}
function close() {
  if (!busy.value) {
    temporary.value = ''
    visible.value = false
  }
}
async function submit() {
  if (busy.value || !canSubmit.value || !detail.value) return
  reasonError.value = ''
  if (props.action === 'ban' && !reason.value.trim()) {
    reasonError.value = '请填写封禁原因。'
    document.getElementById(`${fieldId}-reason`)?.focus()
    return
  }
  busy.value = true
  actionError.value = ''
  const identity = studio.identityVersion(),
    user = detail.value.user
  try {
    if (props.action === 'reset') {
      const result = await adminApi<{ temporary_password: string; user: AdminUser }>(
        `users/${user.id}/reset-password/`,
        'POST',
        { expected_version: user.version },
      )
      if (!active || identity !== studio.identityVersion()) return
      temporary.value = result.temporary_password
      detail.value.user = result.user
      toastSuccess('密码已重置，全部旧会话已撤销。')
    } else {
      const result = await adminApi<AdminUserDetail>(`users/${user.id}/status/`, 'PUT', {
        expected_version: user.version,
        is_active: props.action === 'unban',
        reason: reason.value.trim(),
      })
      if (!active || identity !== studio.identityVersion()) return
      toastSuccess(
        result.user.is_active ? '账号已解封，用户需重新登录。' : '账号已封禁，排队任务已终止。',
      )
      visible.value = false
    }
    emit('changed')
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      actionError.value = (cause as Error).message
      unknownResult.value = cause instanceof ApiError && (cause.status === 0 || cause.status >= 500)
      needsRefresh.value = cause instanceof ApiError && cause.status === 409
    }
  } finally {
    if (active) busy.value = false
  }
}
async function copyPassword() {
  try {
    await navigator.clipboard.writeText(temporary.value)
    toastSuccess('临时密码已复制。')
  } catch {
    toastError('复制失败，请在输入框中查看并手动复制。')
  }
}
onMounted(() => {
  visible.value = true
  void load()
})
</script>

<template>
  <StudioDialog
    :model-value="visible"
    :title="title"
    width="520px"
    :show-close="!busy"
    :close-on-press-escape="!busy"
    @update:model-value="close"
    @closed="emit('close')"
  >
    <div class="admin-user-form">
      <p>
        <strong>{{ user.username }}</strong> · 用户 #{{ user.id }}
      </p>
      <p v-if="loading" class="admin-help" role="status">正在读取最新账号信息…</p>
      <ElAlert v-if="loadError" :title="loadError" type="error" :closable="false" show-icon />
      <ElButton v-if="loadError" :loading="loading" @click="load">重新加载账号信息</ElButton>
      <template v-if="detail && !loadError">
        <ElAlert
          v-if="detail.user.is_superuser"
          title="超级管理员账号不支持此操作，请通过个人中心修改密码。"
          type="warning"
          :closable="false"
          show-icon
        />
        <ElAlert
          v-else-if="alreadyApplied"
          :title="
            action === 'ban'
              ? '该账号已被封禁，请关闭后刷新列表。'
              : '该账号已经解封，请关闭后刷新列表。'
          "
          type="info"
          :closable="false"
          show-icon
        />
        <template v-else-if="action === 'reset'">
          <p v-if="!temporary" class="admin-help">
            将生成临时密码并撤销全部设备的登录会话，用户下次登录必须先修改密码。重置不会自动解除封禁。
          </p>
          <template v-else>
            <ElAlert
              title="请现在保存临时密码，关闭后无法再次查看"
              type="success"
              :closable="false"
              show-icon
            />
            <ElFormItem label="临时密码" :for="`${fieldId}-password`"
              ><ElInput
                :id="`${fieldId}-password`"
                v-model="temporary"
                type="password"
                show-password
                readonly
                autocomplete="off"
            /></ElFormItem>
          </template>
        </template>
        <template v-else-if="action === 'ban'">
          <p class="admin-help">
            将撤销全部登录会话，并终止仍在排队的 {{ detail.tasks.queued }} 个任务。当前
            {{ detail.tasks.running }} 个运行任务可能已发往上游，将按实际结果结算。
          </p>
          <ElFormItem
            label="封禁原因（仅管理员可见）"
            :for="`${fieldId}-reason`"
            :error="reasonError"
            required
            ><ElInput
              :id="`${fieldId}-reason`"
              v-model="reason"
              type="textarea"
              :rows="3"
              maxlength="500"
              show-word-limit
              :disabled="busy || unknownResult"
          /></ElFormItem>
        </template>
        <p v-else class="admin-help">
          恢复账号使用资格，用户需重新登录。今日用量、历史封禁记录和强制改密要求保留。
        </p>
      </template>
      <ElAlert v-if="actionError" :title="actionError" type="error" :closable="false" show-icon />
      <p v-if="unknownResult" class="admin-help">
        操作结果暂时无法确认，请关闭后查看该用户的管理操作记录，再决定是否重新操作。
      </p>
      <ElButton
        v-if="actionError && !unknownResult"
        :loading="loading"
        :disabled="busy"
        @click="load"
        >读取最新账号信息并保留编辑</ElButton
      >
    </div>
    <template #footer>
      <ElButton v-if="temporary" type="primary" @click="copyPassword">复制临时密码</ElButton>
      <template v-else>
        <ElButton :disabled="busy" @click="close">取消</ElButton>
        <ElButton
          :type="action === 'ban' ? 'danger' : 'primary'"
          :disabled="!canSubmit"
          :loading="busy"
          @click="submit"
          >{{
            action === 'reset' ? '确认重置密码' : action === 'ban' ? '确认封禁' : '确认解封'
          }}</ElButton
        >
      </template>
    </template>
  </StudioDialog>
</template>
