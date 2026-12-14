<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { IconSearch, IconRefresh, IconChevronDown } from '@tabler/icons-vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import AdminUserDetailDrawer from './AdminUserDetailDrawer.vue'
import AdminUserActionDialog from './AdminUserActionDialog.vue'
import UserQuotaDialog from './UserQuotaDialog.vue'
import { useAdminUsers } from '../useAdminUsers'
import type { AdminUser } from '../types'
const props = withDefaults(defineProps<{ overridesOnly?: boolean; refreshKey?: number }>(), {
  overridesOnly: false,
})
const emit = defineEmits<{ changed: [] }>()
const route = useRoute(),
  router = useRouter()
const { query, status, quota, sort, page, result, loading, error, apply, reset, load } =
  useAdminUsers(props.overridesOnly)
watch(
  () => props.refreshKey,
  () => void load(),
)
const editing = ref<AdminUser | null>(null)
const actionSelection = ref<{ user: AdminUser; action: 'reset' | 'ban' | 'unban' } | null>(null)
const selectedId = computed(() => {
  const value = Number(route.query.user_id)
  return Number.isSafeInteger(value) && value > 0 ? value : null
})
function open(user: AdminUser) {
  void router.replace({ query: { ...route.query, user_id: String(user.id) } })
}
function close() {
  void router.replace({ query: { ...route.query, user_id: undefined } })
}
function openAction(user: AdminUser, action: string) {
  if (props.overridesOnly || user.is_superuser || !['reset', 'ban', 'unban'].includes(action))
    return
  actionSelection.value = { user, action: action as 'reset' | 'ban' | 'unban' }
}
async function closeAction() {
  const selection = actionSelection.value
  actionSelection.value = null
  await nextTick()
  if (!selection) return
  // 列表刷新会替换行节点；通过账号重新定位按钮，不返回已销毁的菜单项。
  const row = document.querySelector(`[data-user-actions="${selection.user.id}"]`)
  const trigger = row?.querySelector<HTMLElement>(
    selection.action === 'reset' ? '.admin-user-reset-trigger' : '.admin-user-more-trigger',
  )
  ;(trigger || document.querySelector<HTMLElement>('.admin-user-filters input'))?.focus({
    preventScroll: true,
  })
}
async function changed() {
  emit('changed')
  await load()
}
async function quotaSaved() {
  editing.value = null
  await changed()
}
</script>
<template>
  <div class="admin-users-module">
    <header v-if="overridesOnly" class="admin-module-heading">
      <div>
        <h2>个人额度例外</h2>
        <p>集中维护自定义每日上限，恢复默认后将跟随站点规则。</p>
      </div>
      <ElButton :loading="loading" @click="load"><IconRefresh />刷新</ElButton>
    </header>
    <section class="admin-panel">
      <StudioForm class="admin-user-filters" @submit="apply()"
        ><ElInput
          v-model="query"
          :prefix-icon="IconSearch"
          placeholder="搜索用户名或用户 ID"
          aria-label="搜索用户"
          maxlength="150"
          clearable
        /><StudioSelect
          v-model="status"
          label="账号状态"
          :empty-values="[null, undefined]"
          :options="[
            { value: '', label: '全部状态' },
            { value: 'active', label: '正常' },
            { value: 'banned', label: '已封禁' },
          ]"
        /><StudioSelect
          v-if="!overridesOnly"
          v-model="quota"
          label="额度类型"
          :empty-values="[null, undefined]"
          :options="[
            { value: '', label: '全部额度' },
            { value: 'default', label: '跟随默认' },
            { value: 'custom', label: '自定义' },
          ]"
        /><StudioSelect
          v-model="sort"
          label="排序方式"
          :options="[
            { value: 'newest', label: '最新注册' },
            { value: 'usage', label: '今日用量最高' },
          ]"
        />
        <div class="admin-filter-buttons">
          <ElButton type="primary" native-type="submit">筛选</ElButton
          ><ElButton @click="reset">重置</ElButton>
        </div></StudioForm
      >
      <ElAlert v-if="error" :title="error" type="error" :closable="false" show-icon
        ><ElButton @click="load">重新加载</ElButton></ElAlert
      >
      <div v-if="loading" class="admin-loading" role="status">正在读取用户…</div>
      <template v-else-if="result && !error"
        ><div v-if="!result.items.length" class="admin-empty">
          <h3>暂无匹配账号</h3>
          <p>
            {{
              overridesOnly
                ? '尚未设置个人额度，或当前筛选没有结果。'
                : '请调整搜索条件或清除筛选。'
            }}
          </p>
          <ElButton @click="reset">清除筛选</ElButton>
        </div>
        <div v-else class="admin-table-scroll" role="region" aria-label="用户列表" tabindex="0">
          <ElTable :data="result.items" row-key="id" class="admin-user-table"
            ><ElTableColumn label="账号" min-width="185" fixed="left"
              ><template #default="{ row: user }"
                ><ElButton
                  link
                  type="primary"
                  class="admin-user-link"
                  @click="open(user as AdminUser)"
                  >{{ user.username }}</ElButton
                ></template
              ></ElTableColumn
            ><ElTableColumn label="状态" width="100"
              ><template #default="{ row: user }"
                ><ElTag :type="user.is_active ? 'success' : 'danger'">{{
                  user.is_active ? '正常' : '已封禁'
                }}</ElTag></template
              ></ElTableColumn
            ><ElTableColumn label="免费已用 / 预留" min-width="135"
              ><template #default="{ row: user }"
                >{{ user.quota.used }} / {{ user.quota.reserved }} 张</template
              ></ElTableColumn
            ><ElTableColumn label="每日免费额度" min-width="135"
              ><template #default="{ row: user }"
                ><strong
                  >{{ user.quota.limit ?? '不限' }}{{ user.is_superuser ? '' : ' 张' }}</strong
                ><small>{{
                  user.quota.source === 'custom'
                    ? '自定义'
                    : user.is_superuser
                      ? '管理员豁免'
                      : '跟随默认'
                }}</small></template
              ></ElTableColumn
            ><ElTableColumn label="免费剩余" width="110"
              ><template #default="{ row: user }">{{
                user.quota.remaining ?? '不限'
              }}</template></ElTableColumn
            ><ElTableColumn label="永久可用余额" width="125"
              ><template #default="{ row: user }"
                >{{ user.quota.credit_available ?? 0 }} 张</template
              ></ElTableColumn
            ><ElTableColumn v-if="!overridesOnly" label="注册时间" min-width="200"
              ><template #default="{ row: user }"
                ><StudioTime :value="user.created_at" /></template></ElTableColumn
            ><ElTableColumn label="操作" :width="overridesOnly ? 140 : 276" fixed="right"
              ><template #default="{ row: user }"
                ><div class="admin-row-actions" :data-user-actions="user.id">
                  <ElButton link @click="open(user as AdminUser)">详情</ElButton
                  ><ElButton
                    v-if="!user.is_superuser"
                    link
                    type="primary"
                    @click="editing = user as AdminUser"
                    >额度</ElButton
                  ><ElButton
                    v-if="!overridesOnly && !user.is_superuser"
                    link
                    class="admin-user-reset-trigger"
                    @click="openAction(user as AdminUser, 'reset')"
                    >重置密码</ElButton
                  ><ElDropdown
                    v-if="!overridesOnly && !user.is_superuser"
                    trigger="click"
                    @command="(command: string) => openAction(user as AdminUser, command)"
                    ><ElButton
                      link
                      class="admin-user-more-trigger"
                      :aria-label="`${user.username}的更多操作`"
                      >更多<IconChevronDown :size="14" aria-hidden="true" /></ElButton
                    ><template #dropdown
                      ><ElDropdownMenu
                        ><ElDropdownItem
                          :command="user.is_active ? 'ban' : 'unban'"
                          :class="{ 'admin-user-ban-action': user.is_active }"
                          >{{ user.is_active ? '封禁账号' : '解除封禁' }}</ElDropdownItem
                        ></ElDropdownMenu
                      ></template
                    ></ElDropdown
                  >
                </div></template
              ></ElTableColumn
            ></ElTable
          >
        </div>
        <nav class="admin-pagination" aria-label="用户列表分页">
          <ElPagination
            :current-page="page"
            :page-size="result.page_size"
            :total="result.total"
            layout="total, prev, pager, next"
            :pager-count="5"
            background
            @update:current-page="apply"
          /></nav
      ></template>
    </section>
    <AdminUserDetailDrawer
      v-if="selectedId"
      :key="selectedId"
      :user-id="selectedId"
      @close="close"
    />
    <AdminUserActionDialog
      v-if="actionSelection"
      :key="`${actionSelection.user.id}-${actionSelection.action}`"
      :user="actionSelection.user"
      :action="actionSelection.action"
      @close="closeAction"
      @changed="changed"
    />
    <UserQuotaDialog
      v-if="editing"
      :key="editing.id"
      :user="editing"
      @close="editing = null"
      @saved="quotaSaved"
    />
  </div>
</template>
