<script setup lang="ts">
/** 两个管理页面共用的个人额度编辑；冲突时保留草稿，显式刷新基准后再提交。 */
import { computed, onScopeDispose, reactive, ref } from 'vue'
import StudioDialog from '../../../components/StudioDialog.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import type { AdminUser, AdminUserDetail } from '../types'
import { adminApi } from '../service'
import { useStudio } from '../../../studio'
import { fieldRule, integerError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import { toastSuccess } from '../../../shared/toasts'
const props = defineProps<{ user: AdminUser }>()
const emit = defineEmits<{ close: []; saved: [user: AdminUser] }>()
const studio = useStudio(),
  base = ref(props.user),
  busy = ref(false),
  error = ref(''),
  conflict = ref(false)
const form = ref<StudioFormHandle>()
const draft = reactive({
  mode: props.user.quota.source === 'custom' ? 'custom' : 'default',
  limit: props.user.quota.limit ?? 50,
})
const rules = {
  limit: fieldRule((value) =>
    draft.mode === 'custom' ? integerError(value, '每日上限', 0, 2147483647) : '',
  ),
}
const nextLimit = computed(() => (draft.mode === 'custom' ? Number(draft.limit) : null))
const effectiveLimit = computed(() => nextLimit.value ?? base.value.quota.default_limit)
const changed = computed(() => nextLimit.value !== base.value.quota.daily_limit)
let active = true
onScopeDispose(() => {
  active = false
})
async function reload() {
  if (busy.value) return
  busy.value = true
  const identity = studio.identityVersion()
  try {
    const data = await adminApi<AdminUserDetail>(`users/${props.user.id}/`)
    if (active && identity === studio.identityVersion()) {
      base.value = data.user
      conflict.value = false
      error.value = '已读取最新规则，编辑内容已保留，请核对后保存。'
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
async function save() {
  if (busy.value || conflict.value || !changed.value || !(await form.value?.validate())) return
  if (busy.value || conflict.value) return
  busy.value = true
  error.value = ''
  const identity = studio.identityVersion()
  try {
    const data = await adminApi<AdminUserDetail>(`users/${props.user.id}/quota/`, 'PUT', {
      daily_limit: nextLimit.value,
      expected_version: base.value.version,
      expected_policy_version: base.value.quota.policy_version,
    })
    if (active && identity === studio.identityVersion()) {
      toastSuccess('个人额度已更新。')
      emit('saved', data.user)
    }
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      error.value = (cause as Error).message
      conflict.value = true
    }
  } finally {
    if (active) busy.value = false
  }
}
</script>
<template>
  <StudioDialog
    :model-value="true"
    title="调整个人额度"
    width="520px"
    :show-close="!busy"
    :close-on-press-escape="!busy"
    @update:model-value="!busy && emit('close')"
  >
    <div class="admin-user-form">
      <p>
        <strong>{{ user.username }}</strong> · 用户 #{{ user.id }}
      </p>
      <p class="admin-help">
        当前每日 {{ base.quota.limit }} 张，今日已用 {{ base.quota.used }} 张、预留
        {{ base.quota.reserved }} 张。
      </p>
      <ElAlert v-if="error" :title="error" type="warning" :closable="false" show-icon />
      <ElButton v-if="conflict" :loading="busy" @click="reload">读取最新规则并保留编辑</ElButton>
      <StudioForm ref="form" :model="draft" :rules="rules" :disabled="busy" @submit="save">
        <StudioSelect
          v-model="draft.mode"
          label="额度模式"
          :options="[
            { value: 'default', label: '跟随站点默认' },
            { value: 'custom', label: '自定义每日上限' },
          ]"
        />
        <ElFormItem v-if="draft.mode === 'custom'" label="每日上限（张）" prop="limit"
          ><ElInput v-model.number="draft.limit" type="number" min="0" max="2147483647" step="1"
        /></ElFormItem>
        <p class="admin-help">
          0 表示没有每日免费额度，仍可使用永久余额。此处不修改永久余额，所有生成仍受全站总额约束。
        </p>
        <p class="admin-quota-preview">
          每日免费额度 {{ base.quota.limit }} → {{ effectiveLimit }} 张，保存后免费剩余
          {{ Math.max(0, effectiveLimit - base.quota.used - base.quota.reserved) }} 张。
        </p>
        <p v-if="nextLimit === null" class="admin-help">保存后立即使用当前站点默认上限。</p>
      </StudioForm>
    </div>
    <template #footer
      ><ElButton :disabled="busy" @click="emit('close')">取消</ElButton
      ><ElButton type="primary" :loading="busy" :disabled="!changed || conflict" @click="save"
        >保存额度</ElButton
      ></template
    >
  </StudioDialog>
</template>
