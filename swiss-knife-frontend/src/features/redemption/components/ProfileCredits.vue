<script setup lang="ts">
/** 个人兑换与流水；身份切换或页面卸载后拒绝旧请求回写。 */
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { api } from '../../../api'
import { useStudio } from '../../../studio'
import { fieldRule } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import type { CreditEntry, Page, RedeemResult } from '../types'
import { creditEntryLabel } from '../format'

const studio = useStudio()
const quota = computed(() => studio.session.value.quota)
const code = ref(''),
  busy = ref(false),
  error = ref(''),
  success = ref('')
const form = ref<StudioFormHandle>()
const rules = {
  code: fieldRule((value) =>
    /^[A-Z2-7]{32}$/i.test(String(value).replace(/[\s-]+/g, '')) ? '' : '请输入完整的兑换码。',
  ),
}
const ledger = ref<Page<CreditEntry> | null>(null),
  page = ref(1),
  loading = ref(false),
  ledgerError = ref('')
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
  ledgerError.value = ''
  try {
    const data = await api<Page<CreditEntry>>(`profile/credits/?page=${page.value}`)
    if (active && current === version && identity === studio.identityVersion()) ledger.value = data
  } catch (cause) {
    if (active && current === version && identity === studio.identityVersion()) {
      ledgerError.value = (cause as Error).message
      studio.handleUnauthorized(cause)
    }
  } finally {
    if (active && current === version) loading.value = false
  }
}
async function redeem() {
  if (busy.value || !(await form.value?.validate()) || busy.value) return
  const identity = studio.identityVersion()
  busy.value = true
  error.value = success.value = ''
  try {
    const result = await api<RedeemResult>('profile/redeem/', { code: code.value })
    if (!active || identity !== studio.identityVersion()) return
    studio.applySession(result.session)
    success.value = result.already_redeemed
      ? `此码已为你兑换 ${result.amount} 张，额度已到账，无需重复兑换。`
      : `兑换成功，永久余额增加 ${result.amount} 张。`
    code.value = ''
    if (page.value === 1) void load()
    else page.value = 1
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      error.value = (cause as Error).message
      studio.handleUnauthorized(cause)
    }
  } finally {
    if (active) busy.value = false
  }
}
watch(page, load, { immediate: true })
async function refreshQuota() {
  const identity = studio.identityVersion()
  try {
    await studio.refreshSession()
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      ledgerError.value = (cause as Error).message
      studio.handleUnauthorized(cause)
    }
  }
}
function refresh() {
  void Promise.allSettled([load(), refreshQuota()])
}
onMounted(refreshQuota)
</script>

<template>
  <div class="profile-credit-content">
    <section class="profile-balance-panel" aria-label="我的生图额度">
      <div class="profile-balance-item">
        <span>今日免费剩余</span>
        <ElStatistic :value="quota?.free_remaining ?? quota?.remaining ?? 0"
          ><template #suffix>张</template></ElStatistic
        >
        <p>每日 {{ quota?.limit ?? 0 }} 张 · 北京时间零点重置</p>
      </div>
      <div class="profile-balance-item">
        <span>永久可用余额</span>
        <ElStatistic :value="quota?.credit_available ?? 0"
          ><template #suffix>张</template></ElStatistic
        >
        <p>
          永久有效<span v-if="quota?.credit_reserved">
            · 任务预留 {{ quota.credit_reserved }} 张</span
          >
        </p>
      </div>
      <p class="profile-balance-rule">
        优先使用每日免费额度，不足时使用永久余额。所有生成均受全站每日上限限制。
      </p>
    </section>
    <section class="profile-redeem-panel" aria-labelledby="redeem-title">
      <div class="profile-section-heading">
        <h2 id="redeem-title">兑换额度</h2>
        <span>到账余额永久有效</span>
      </div>
      <StudioForm ref="form" :model="{ code }" :rules="rules" :disabled="busy" @submit="redeem">
        <ElFormItem label="兑换码" prop="code">
          <div class="profile-redeem-input">
            <ElInput
              v-model="code"
              placeholder="粘贴你的兑换码"
              :maxlength="200"
              autocomplete="off"
              spellcheck="false"
              aria-describedby="redeem-help"
            />
            <ElButton type="primary" native-type="submit" :loading="busy">兑换</ElButton>
          </div>
        </ElFormItem>
        <p id="redeem-help" class="profile-help">
          每个兑换码仅可使用一次，请在兑换截止时间前使用。
        </p>
        <ElAlert v-if="error" :title="error" type="error" :closable="false" show-icon />
        <p v-if="error" class="profile-help">
          若连接中断，可重新提交同一码，已到账额度不会重复增加。
        </p>
        <ElAlert
          v-if="success"
          :title="success"
          type="success"
          :closable="false"
          show-icon
          role="status"
        />
      </StudioForm>
    </section>
    <section class="profile-ledger" aria-labelledby="credit-ledger-title">
      <div class="profile-section-heading">
        <h2 id="credit-ledger-title">余额明细</h2>
        <ElButton text :loading="loading" @click="refresh">刷新</ElButton>
      </div>
      <ElAlert v-if="ledgerError" :title="ledgerError" type="error" :closable="false"
        ><ElButton @click="load">重新加载</ElButton></ElAlert
      >
      <p v-if="loading && !ledger" class="profile-help" role="status">正在读取余额明细…</p>
      <ElEmpty
        v-else-if="ledger && !ledger.total"
        description="暂无余额变动，兑换后可在这里查看明细"
        :image-size="64"
      />
      <ul v-else-if="ledger" class="profile-ledger-list" :aria-busy="loading">
        <li v-for="entry in ledger.items" :key="entry.id">
          <div>
            <strong>{{ creditEntryLabel(entry) }}</strong><StudioTime :value="entry.created_at" />
          </div>
          <div class="profile-ledger-value">
            <strong :class="{ 'credit-positive': entry.amount > 0 }"
              >{{ entry.amount > 0 ? '+' : ''
              }}{{
                entry.amount
                  ? `${entry.amount} 张`
                  : entry.reserved_change > 0
                    ? `预留 ${entry.reserved_change} 张`
                    : `释放 ${-entry.reserved_change} 张`
              }}</strong
            >
            <span>当时可用 {{ entry.balance_after - entry.reserved_after }} 张</span>
          </div>
        </li>
      </ul>
      <nav
        v-if="ledger && ledger.total > ledger.page_size"
        aria-label="余额明细分页"
        class="profile-pagination"
      >
        <ElPagination
          v-model:current-page="page"
          :page-size="ledger.page_size"
          :total="ledger.total"
          layout="prev, pager, next"
          :pager-count="5"
        />
      </nav>
    </section>
  </div>
</template>
