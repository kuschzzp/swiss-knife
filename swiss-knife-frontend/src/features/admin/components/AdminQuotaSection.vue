<script setup lang="ts">
/** 配额页独立维护用量、默认规则及变更预览，个人例外复用用户额度用例。 */
import { computed, onMounted, onScopeDispose, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { adminApi } from '../service'
import type { AdminPolicyPreview, AdminQuotaOverview } from '../types'
import { quotaSegments } from '../quota'
import AdminUsersSection from './AdminUsersSection.vue'
import AdminEvents from './AdminEvents.vue'
import StudioDialog from '../../../components/StudioDialog.vue'
import { fieldRule, integerError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import { useStudio } from '../../../studio'
import { toastSuccess } from '../../../shared/toasts'
const studio = useStudio()
const data = ref<AdminQuotaOverview | null>(null),
  loading = ref(false),
  busy = ref(false),
  error = ref('')
const preview = ref<AdminPolicyPreview | null>(null),
  reviewing = ref(false),
  form = ref<StudioFormHandle>()
const draft = reactive({ daily_user_limit: 50, daily_site_limit: 1000 })
const rules = {
  daily_user_limit: fieldRule((value) => integerError(value, '默认个人上限', 0, 2147483647)),
  daily_site_limit: fieldRule((value) => integerError(value, '全站每日上限', 0, 2147483647)),
}
const changed = computed(() =>
  Boolean(
    data.value &&
    (data.value.policy.daily_user_limit !== draft.daily_user_limit ||
      data.value.policy.daily_site_limit !== draft.daily_site_limit),
  ),
)
const valid = computed(
  () =>
    !integerError(draft.daily_user_limit, '默认个人上限', 0, 2147483647) &&
    !integerError(draft.daily_site_limit, '全站每日上限', 0, 2147483647),
)
const segments = computed(() =>
  data.value
    ? quotaSegments(
        data.value.policy.daily_site_limit,
        data.value.usage.used,
        data.value.usage.reserved,
      )
    : { used: 0, reserved: 0 },
)
let active = true,
  version = 0
let pollTimer: ReturnType<typeof setInterval> | undefined
onScopeDispose(() => {
  active = false
  version++
  clearInterval(pollTimer)
})
watch(draft, () => {
  preview.value = null
})
function discard() {
  if (data.value)
    Object.assign(draft, {
      daily_user_limit: data.value.policy.daily_user_limit,
      daily_site_limit: data.value.policy.daily_site_limit,
    })
}
async function load(options?: { silent?: boolean }) {
  if (loading.value || busy.value) return
  const current = ++version,
    identity = studio.identityVersion()
  loading.value = true
  if (!options?.silent) error.value = ''
  try {
    const result = await adminApi<AdminQuotaOverview>('policy/overview/')
    if (active && current === version && identity === studio.identityVersion()) {
      const preserve = changed.value
      data.value = result
      if (!preserve) discard()
    }
  } catch (cause) {
    if (active && current === version && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      if (!options?.silent) error.value = (cause as Error).message
    }
  } finally {
    if (active && current === version) loading.value = false
  }
}
async function review() {
  if (busy.value || !changed.value || !(await form.value?.validate())) return
  if (busy.value) return
  busy.value = true
  error.value = ''
  const identity = studio.identityVersion()
  try {
    const result = await adminApi<AdminPolicyPreview>('policy/preview/', 'POST', { ...draft })
    if (active && identity === studio.identityVersion()) {
      preview.value = result
      reviewing.value = true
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
  if (busy.value || !preview.value) return
  version++
  loading.value = false
  busy.value = true
  error.value = ''
  const identity = studio.identityVersion()
  try {
    const result = await adminApi<AdminQuotaOverview>('policy/', 'PUT', {
      ...preview.value.after,
      preview_token: preview.value.preview_token,
    })
    if (active && identity === studio.identityVersion()) {
      data.value = result
      discard()
      reviewing.value = false
      toastSuccess('全站配额规则已更新。')
    }
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      error.value = (cause as Error).message
      preview.value = null
    }
  } finally {
    if (active) busy.value = false
  }
}
async function confirmLeaving() {
  if (!changed.value || !studio.session.value.user?.is_superuser) return true
  if (busy.value) return false
  try {
    await ElMessageBox.confirm('配额规则有未保存修改，离开后将放弃这些内容。', '放弃未保存修改？', {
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
onMounted(() => {
  void load()
  pollTimer = setInterval(() => {
    if (
      document.visibilityState === 'visible' &&
      studio.ready.value &&
      studio.session.value.user?.is_superuser &&
      !reviewing.value
    )
      void load({ silent: true })
  }, 30_000)
})
</script>
<template>
  <div class="admin-quota-module">
    <ElAlert v-if="error && !reviewing" :title="error" type="error" :closable="false" show-icon
      ><ElButton :disabled="busy" @click="load()">重新加载</ElButton></ElAlert
    >
    <div v-if="loading && !data" class="admin-loading" role="status">正在读取配额…</div>
    <template v-if="data">
      <section class="admin-panel admin-quota-usage">
        <header class="admin-panel-header">
          <h3>今日全站额度</h3>
          <div class="admin-quota-usage-actions">
            <span class="admin-context-label">{{ data.usage.date }} · 北京时间</span>
            <ElButton link :loading="loading" :disabled="busy" @click="load()">刷新用量</ElButton>
          </div>
        </header>
        <div class="admin-quota-numbers">
          <div>
            <span>全站每日上限</span
            ><strong>{{ data.policy.daily_site_limit }}<small>张</small></strong>
          </div>
          <div>
            <span><i class="admin-quota-dot used"></i>已用</span
            ><strong>{{ data.usage.used }}</strong>
          </div>
          <div>
            <span><i class="admin-quota-dot reserved"></i>任务预留</span
            ><strong>{{ data.usage.reserved }}</strong>
          </div>
          <div>
            <span>剩余可用</span><strong>{{ data.usage.remaining }}</strong>
          </div>
        </div>
        <div
          class="admin-quota-meter"
          role="progressbar"
          aria-label="全站额度占用"
          :aria-valuemin="0"
          :aria-valuemax="Math.max(1, data.policy.daily_site_limit)"
          :aria-valuenow="
            Math.min(
              data.usage.used + data.usage.reserved,
              Math.max(1, data.policy.daily_site_limit),
            )
          "
          :aria-valuetext="`已用 ${data.usage.used} 张，预留 ${data.usage.reserved} 张，剩余 ${data.usage.remaining} 张`"
        >
          <span class="used" :style="{ width: `${segments.used}%` }"></span
          ><span class="reserved" :style="{ width: `${segments.reserved}%` }"></span>
        </div>
        <ElAlert
          v-if="data.usage.used + data.usage.reserved > data.policy.daily_site_limit"
          title="已用和预留超过当前上限，暂不接受新的普通用户任务"
          type="warning"
          :closable="false"
        />
        <footer class="admin-quota-caption">
          <span>更新于 <StudioTime :value="data.usage.updated_at" /></span
          ><span>下次重置 <StudioTime :value="data.usage.reset_at" /></span>
        </footer>
      </section>
      <section class="admin-panel admin-quota-rules">
        <header class="admin-panel-header">
          <h3>默认额度规则</h3>
          <ElTag v-if="changed" type="warning">有未保存修改</ElTag>
        </header>
        <p class="admin-help">
          普通用户按实际生成张数结算，进行中任务先预留；管理员豁免个人与全站额度。
        </p>
        <StudioForm ref="form" :model="draft" :rules="rules" :disabled="busy" @submit="review"
          ><div class="admin-quota-rule-fields">
            <ElFormItem label="默认个人每日免费额度（张 / 人）" prop="daily_user_limit"
              ><ElInput
                v-model.number="draft.daily_user_limit"
                type="number"
                min="0"
                max="2147483647"
                step="1"
              />
              <p class="admin-help">
                {{ data.following_users }} 个普通账号跟随默认，{{ data.custom_users }}
                个账号使用自定义上限。
              </p></ElFormItem
            ><ElFormItem label="全站每日总上限（张）" prop="daily_site_limit"
              ><ElInput
                v-model.number="draft.daily_site_limit"
                type="number"
                min="0"
                max="2147483647"
                step="1"
              />
              <p class="admin-help">
                所有普通用户共同使用，免费和永久余额生成都受此限制。
              </p></ElFormItem
            >
          </div>
          <div class="admin-quota-rule-footer">
            <p class="admin-help">
              个人填 0 表示无每日免费额度，仍可用永久余额；全站填 0
              暂停普通用户生成。调整不影响已有任务和余额。
            </p>
            <div>
              <ElButton :disabled="!changed || busy" @click="discard">放弃修改</ElButton
              ><ElButton
                type="primary"
                native-type="submit"
                :disabled="!changed || !valid"
                :loading="busy"
                >预览并保存</ElButton
              >
            </div>
          </div></StudioForm
        >
      </section>
      <AdminUsersSection overrides-only :refresh-key="data.policy.version" @changed="load" />
      <section class="admin-panel admin-quota-events">
        <header class="admin-panel-header">
          <h3>近期配额变更</h3>
          <span class="admin-context-label">最近 20 条</span>
        </header>
        <AdminEvents :events="data.events" />
      </section>
    </template>
    <StudioDialog
      v-if="reviewing"
      :model-value="true"
      title="确认配额规则变更"
      width="600px"
      :show-close="!busy"
      :close-on-press-escape="!busy"
      @update:model-value="!busy && (reviewing = false)"
      ><div class="admin-user-form">
        <template v-if="preview"
          ><dl class="admin-detail-rows">
            <div>
              <dt>默认个人每日上限</dt>
              <dd>
                {{ preview.before.daily_user_limit }} → {{ preview.after.daily_user_limit }} 张
              </dd>
            </div>
            <div>
              <dt>全站每日总上限</dt>
              <dd>
                {{ preview.before.daily_site_limit }} → {{ preview.after.daily_site_limit }} 张
              </dd>
            </div>
          </dl>
          <p>
            默认个人上限适用于 {{ preview.following_users }} 个普通账号；{{ preview.custom_users }}
            个自定义账号保留个人设置。所有普通账号均受全站总上限约束。
          </p>
          <ElAlert
            v-if="preview.after.daily_site_limit < preview.usage.used + preview.usage.reserved"
            :title="`全站今日已用和预留合计 ${preview.usage.used + preview.usage.reserved} 张，保存后将暂停新任务；已接受任务继续结算。`"
            type="warning"
            :closable="false" /></template
        ><ElAlert v-if="error" :title="error" type="error" :closable="false" show-icon /><ElButton
          v-if="!preview"
          :loading="busy"
          @click="review"
          >重新读取影响预览</ElButton
        >
      </div>
      <template #footer
        ><ElButton :disabled="busy" @click="reviewing = false">继续编辑</ElButton
        ><ElButton type="primary" :loading="busy" :disabled="!preview" @click="save"
          >确认保存</ElButton
        ></template
      ></StudioDialog
    >
  </div>
</template>
