<script setup lang="ts">
/** 账号只读详情；账号操作统一由用户列表发起。 */
import { computed, onMounted, onScopeDispose, ref } from 'vue'
import StudioDrawer from '../../../components/StudioDrawer.vue'
import AdminEvents from './AdminEvents.vue'
import { adminApi } from '../service'
import type { AdminUserDetail } from '../types'
import { useStudio } from '../../../studio'
import { statusLabels } from '../../../api'
import { quotaSegments } from '../quota'

const props = defineProps<{ userId: number }>()
const emit = defineEmits<{ close: [] }>()
const studio = useStudio()
const detail = ref<AdminUserDetail | null>(null),
  loading = ref(false),
  error = ref(''),
  tab = ref('overview')
const quotaSource = computed(() => {
  if (detail.value?.user.is_superuser) return '管理员豁免'
  return detail.value?.user.quota.source === 'custom' ? '自定义额度' : '跟随站点默认'
})
const occupiedPercent = computed(() => {
  const quota = detail.value?.user.quota
  if (!quota || quota.limit === null) return 0
  const segments = quotaSegments(quota.limit, quota.used, quota.reserved)
  return segments.used + segments.reserved
})
let active = true,
  version = 0
onScopeDispose(() => {
  active = false
  version++
})
async function load() {
  const current = ++version,
    identity = studio.identityVersion()
  loading.value = true
  error.value = ''
  try {
    const data = await adminApi<AdminUserDetail>(`users/${props.userId}/`)
    if (active && current === version && identity === studio.identityVersion()) detail.value = data
  } catch (cause) {
    if (active && current === version && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      error.value = (cause as Error).message
    }
  } finally {
    if (active && current === version) loading.value = false
  }
}
onMounted(load)
</script>
<template>
  <StudioDrawer
    :model-value="true"
    class="admin-user-drawer"
    title="账号详情"
    size="620px"
    @update:model-value="emit('close')"
  >
    <div class="admin-user-detail">
      <ElSkeleton v-if="loading && !detail" :rows="8" animated aria-label="正在读取账号" />
      <ElAlert v-if="error" :title="error" type="error" :closable="false" show-icon>
        <ElButton :loading="loading" @click="load">重新加载</ElButton>
      </ElAlert>
      <template v-if="detail">
        <header class="admin-user-heading">
          <ElAvatar :size="48" shape="square" class="admin-user-initial" aria-hidden="true">{{
            detail.user.username.slice(0, 1).toUpperCase()
          }}</ElAvatar>
          <div>
            <h2>{{ detail.user.username }}</h2>
            <p>
              用户 #{{ detail.user.id }} ·
              {{ detail.user.is_superuser ? '超级管理员' : '普通用户' }}
            </p>
          </div>
          <ElTag :type="detail.user.is_active ? 'success' : 'danger'">{{
            detail.user.is_active ? '正常' : '已封禁'
          }}</ElTag>
        </header>
        <ElAlert
          v-if="detail.user.ban_reason"
          title="封禁原因"
          type="warning"
          :description="detail.user.ban_reason"
          :closable="false"
          show-icon
        />
        <ElAlert
          v-if="detail.user.must_change_password"
          title="下次登录必须修改临时密码"
          type="info"
          :closable="false"
          show-icon
        />
        <ElCard shadow="never" class="admin-user-quota-summary">
          <div class="admin-user-quota-summary-content">
            <div>
              <p class="admin-user-eyebrow">今日免费剩余</p>
              <p class="admin-user-summary-note">
                {{
                  detail.user.is_superuser
                    ? '生图额度不限'
                    : `每日上限 ${detail.user.quota.limit} 张`
                }}
              </p>
              <ElTag size="small" type="info" effect="plain">{{ quotaSource }}</ElTag>
            </div>
            <ElStatistic
              :value="detail.user.quota.remaining ?? 0"
              :formatter="
                (value: number) =>
                  detail?.user.quota.remaining === null ? '不限' : value.toLocaleString('zh-CN')
              "
            >
              <template v-if="detail.user.quota.remaining !== null" #suffix>张</template>
            </ElStatistic>
          </div>
        </ElCard>
        <ElDescriptions v-if="!detail.user.is_superuser" :column="2" border>
          <ElDescriptionsItem label="永久可用余额"
            >{{ detail.user.quota.credit_available ?? 0 }} 张</ElDescriptionsItem
          >
          <ElDescriptionsItem label="余额任务预留"
            >{{ detail.user.quota.credit_reserved ?? 0 }} 张</ElDescriptionsItem
          >
        </ElDescriptions>
        <ElTabs v-model="tab" class="admin-user-tabs" aria-label="账号详情分区">
          <ElTabPane label="概况" name="overview">
            <div class="admin-user-overview">
              <ElCard shadow="never" class="admin-user-detail-card">
                <template #header><h3>账号资料</h3></template>
                <ElDescriptions :column="1" border>
                  <ElDescriptionsItem label="注册时间"
                    ><StudioTime :value="detail.user.created_at"
                  /></ElDescriptionsItem>
                  <ElDescriptionsItem label="最近登录"
                    ><StudioTime :value="detail.user.last_login_at" placeholder="暂无记录"
                  /></ElDescriptionsItem>
                </ElDescriptions>
              </ElCard>
              <ElCard shadow="never" class="admin-user-detail-card">
                <template #header
                  ><div class="admin-user-section-heading">
                    <h3>今日额度</h3>
                    <span>北京时间每日重置</span>
                  </div></template
                >
                <div class="admin-user-quota-stats">
                  <ElStatistic
                    title="每日上限"
                    :value="detail.user.quota.limit ?? 0"
                    :formatter="
                      (value: number) =>
                        detail?.user.quota.limit === null ? '不限' : value.toLocaleString('zh-CN')
                    "
                  />
                  <ElStatistic title="已用（张）" :value="detail.user.quota.used" />
                  <ElStatistic title="预留（张）" :value="detail.user.quota.reserved" />
                </div>
                <ElProgress
                  v-if="!detail.user.is_superuser"
                  :percentage="occupiedPercent"
                  :show-text="false"
                  :stroke-width="6"
                  :aria-label="`已用与预留合计 ${detail.user.quota.used + detail.user.quota.reserved} 张`"
                />
                <p class="admin-help admin-user-quota-note">
                  {{
                    detail.user.is_superuser
                      ? '管理员豁免生图额度。'
                      : '个人剩余同时受全站额度限制，预留额度将在任务结束后结算。'
                  }}
                </p>
                <ElAlert
                  v-if="
                    detail.user.quota.limit !== null &&
                    detail.user.quota.used + detail.user.quota.reserved > detail.user.quota.limit
                  "
                  title="已用与预留超过当前上限，已接受任务继续结算。"
                  type="warning"
                  :closable="false"
                  show-icon
                />
              </ElCard>
            </div>
          </ElTabPane>
          <ElTabPane label="任务" name="tasks">
            <ElCard shadow="never" class="admin-user-detail-card">
              <template #header>
                <div class="admin-user-section-heading">
                  <h3>最近任务</h3>
                  <RouterLink
                    :to="{
                      name: 'admin',
                      query: { tab: 'jobs', q: detail.user.username },
                    }"
                    >查看全部任务 →</RouterLink
                  >
                </div>
              </template>
              <div class="admin-user-task-summary">
                <ElTag type="info" effect="plain">排队 {{ detail.tasks.queued }}</ElTag
                ><ElTag type="info" effect="plain">运行 {{ detail.tasks.running }}</ElTag
                ><span>最近保留的 {{ detail.jobs.length }} 条</span>
              </div>
              <ElEmpty
                v-if="!detail.jobs.length"
                description="暂无保留期内的任务"
                :image-size="64"
              />
              <ul v-else class="admin-user-jobs">
                <li v-for="job in detail.jobs" :key="job.id">
                  <div class="admin-user-job-heading">
                    <strong>{{ job.model_name }}</strong><ElTag
                      :type="
                        job.status === 'succeeded'
                          ? 'success'
                          : job.status === 'failed' || job.status === 'uncertain'
                            ? 'danger'
                            : 'info'
                      "
                      size="small"
                      >{{ statusLabels[job.status] }}</ElTag
                    >
                  </div>
                  <div class="admin-user-job-meta">
                    <span
                      >{{ job.id.slice(0, 8) }} · {{ job.actual_count }} / {{ job.count }} 张</span
                    ><StudioTime :value="job.created_at" />
                  </div>
                </li>
              </ul>
            </ElCard>
          </ElTabPane>
          <ElTabPane label="操作记录" name="events">
            <ElCard shadow="never" class="admin-user-detail-card">
              <template #header><h3>管理操作记录</h3></template>
              <ElEmpty
                v-if="!detail.events.length"
                description="暂无管理操作记录"
                :image-size="64"
              />
              <AdminEvents v-else :events="detail.events" />
            </ElCard>
          </ElTabPane>
        </ElTabs>
      </template>
    </div>
  </StudioDrawer>
</template>
