<script setup lang="ts">
/** 独立兑换码管理；列表仅显示掩码，完整码仅在明确发放操作中获取。 */
import { computed, onScopeDispose, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { IconPlus, IconSearch } from '@tabler/icons-vue'
import StudioDialog from '../../../components/StudioDialog.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import { adminApi } from '../service'
import { useStudio } from '../../../studio'
import { requestId } from '../../../api'
import { fieldRule, integerError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import { toastSuccess } from '../../../shared/toasts'
import { beijingInput, codeStatusLabels, deliveryCsv, expiryIso } from '../../redemption/format'
import type {
  BatchDelivery,
  CodeStatus,
  Page,
  RedemptionBatch,
  RedemptionCode,
} from '../../redemption/types'

const studio = useStudio(),
  route = useRoute(),
  router = useRouter()
const result = ref<Page<RedemptionCode> | null>(null),
  loading = ref(false),
  error = ref('')
const query = computed(() => (typeof route.query.q === 'string' ? route.query.q : ''))
const status = computed(() =>
  ['available', 'redeemed', 'expired', 'revoked'].includes(String(route.query.status))
    ? String(route.query.status)
    : '',
)
const page = computed(() => Math.min(10000, Math.max(1, Math.trunc(Number(route.query.page) || 1))))
const searchDraft = ref(query.value),
  statusDraft = ref(status.value)
const creating = ref(false),
  busy = ref(false),
  createError = ref(''),
  generateForm = ref<StudioFormHandle>()
const draft = reactive({
  note: '',
  count: 1,
  amount: 100,
  expires_at: beijingInput(new Date(Date.now() + 7 * 86_400_000)),
})
const rules = {
  count: fieldRule((value) => integerError(value, '生成数量', 1, 1000)),
  amount: fieldRule((value) => integerError(value, '每码张数', 1, 1_000_000)),
  expires_at: fieldRule((value) => {
    const iso = expiryIso(String(value ?? ''))
    return iso && Date.parse(iso) > Date.now() ? '' : '请选择晚于当前时间的北京时间。'
  }),
}
let attempt: { fingerprint: string; id: string } | null = null
const deliveryBatch = ref<string | null>(null),
  delivery = ref<BatchDelivery | null>(null),
  deliveryLoading = ref(false),
  deliveryError = ref('')
const copying = ref(false),
  singleCode = ref('')
let active = true,
  version = 0,
  deliveryVersion = 0
onScopeDispose(() => {
  active = false
  version++
  deliveryVersion++
  singleCode.value = ''
  delivery.value = null
})
function valid(identity: number) {
  return active && identity === studio.identityVersion()
}
function failure(cause: unknown) {
  studio.handleUnauthorized(cause, false)
  return (cause as Error).message
}
async function load() {
  const current = ++version,
    identity = studio.identityVersion()
  loading.value = true
  error.value = ''
  const params = new URLSearchParams({ page: String(page.value) })
  if (query.value) params.set('q', query.value)
  if (status.value) params.set('status', status.value)
  try {
    const data = await adminApi<Page<RedemptionCode>>(`redemption-codes/?${params}`)
    if (valid(identity) && current === version) {
      if (data.total && (page.value - 1) * data.page_size >= data.total) {
        void navigate(Math.ceil(data.total / data.page_size))
        return
      }
      result.value = data
    }
  } catch (cause) {
    if (valid(identity) && current === version) error.value = failure(cause)
  } finally {
    if (active && current === version) loading.value = false
  }
}
function navigate(next = 1, reset = false) {
  return router.replace({
    query: {
      tab: 'redemptions',
      ...(!reset && searchDraft.value.trim() ? { q: searchDraft.value.trim() } : {}),
      ...(!reset && statusDraft.value ? { status: statusDraft.value } : {}),
      ...(next > 1 ? { page: String(next) } : {}),
    },
  })
}
async function filter() {
  await navigate()
  void load()
}
async function reset() {
  searchDraft.value = statusDraft.value = ''
  await navigate(1, true)
  void load()
}
async function generate() {
  if (busy.value || !(await generateForm.value?.validate()) || busy.value) return
  const body = { ...draft, expires_at: expiryIso(draft.expires_at)! },
    fingerprint = JSON.stringify(body)
  if (!attempt || attempt.fingerprint !== fingerprint) attempt = { fingerprint, id: requestId() }
  const identity = studio.identityVersion()
  busy.value = true
  createError.value = ''
  try {
    const batch = await adminApi<RedemptionBatch>('redemption-batches/', 'POST', {
      ...body,
      request_id: attempt.id,
    })
    if (!valid(identity)) return
    creating.value = false
    attempt = null
    toastSuccess(`已生成 ${batch.count} 个兑换码。`)
    await openDelivery(batch.id)
    void load()
  } catch (cause) {
    if (valid(identity)) createError.value = failure(cause)
  } finally {
    if (active) busy.value = false
  }
}
async function openDelivery(batchId: string) {
  deliveryBatch.value = batchId
  delivery.value = null
  const current = ++deliveryVersion,
    identity = studio.identityVersion()
  deliveryError.value = ''
  deliveryLoading.value = true
  try {
    const data = await adminApi<BatchDelivery>(`redemption-batches/${batchId}/delivery/`)
    if (valid(identity) && current === deliveryVersion && deliveryBatch.value === batchId)
      delivery.value = data
  } catch (cause) {
    if (valid(identity) && current === deliveryVersion) deliveryError.value = failure(cause)
  } finally {
    if (active && current === deliveryVersion) deliveryLoading.value = false
  }
}
function closeDelivery() {
  deliveryVersion++
  deliveryBatch.value = null
  delivery.value = null
  deliveryError.value = ''
}
async function copyText(text: string) {
  const identity = studio.identityVersion()
  try {
    await navigator.clipboard.writeText(text)
    if (valid(identity)) {
      deliveryError.value = ''
      toastSuccess('兑换码已复制。')
    }
  } catch {
    if (valid(identity))
      deliveryError.value = '复制失败，可选中下方完整兑换码手动复制；整批发放也可导出 CSV。'
  }
}
async function copyCode(code: RedemptionCode) {
  if (copying.value) return
  const identity = studio.identityVersion()
  copying.value = true
  deliveryError.value = ''
  try {
    const data = await adminApi<{ code: string }>(`redemption-codes/${code.id}/delivery/`)
    if (valid(identity)) {
      singleCode.value = data.code
      await copyText(data.code)
    }
  } catch (cause) {
    if (valid(identity)) {
      const message = failure(cause)
      await load()
      if (valid(identity)) error.value = message
    }
  } finally {
    if (active) copying.value = false
  }
}
function exportCsv() {
  if (!delivery.value?.codes.length) return
  const url = URL.createObjectURL(
    new Blob([deliveryCsv(delivery.value)], { type: 'text/csv;charset=utf-8' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download = `兑换码-${delivery.value.batch.id.slice(0, 8)}.csv`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  toastSuccess(`已导出本批次 ${delivery.value.codes.length} 个可发放兑换码。`)
}
async function revoke(code: RedemptionCode) {
  if (busy.value) return
  const identity = studio.identityVersion()
  try {
    await ElMessageBox.confirm(
      `作废 ${code.masked_code} 后将无法兑换，已线下发出的码也会失效。`,
      '作废兑换码',
      {
        confirmButtonText: '确认作废',
        cancelButtonText: '取消',
        type: 'warning',
        autofocus: false,
        closeOnClickModal: false,
      },
    )
  } catch {
    return
  }
  if (!valid(identity)) return
  busy.value = true
  error.value = ''
  try {
    await adminApi(`redemption-codes/${code.id}/revoke/`, 'POST', {})
    if (valid(identity)) {
      toastSuccess('兑换码已作废。')
      void load()
    }
  } catch (cause) {
    if (valid(identity)) error.value = failure(cause)
  } finally {
    if (active) busy.value = false
  }
}
watch(
  () => route.fullPath,
  () => {
    searchDraft.value = query.value
    statusDraft.value = status.value
    void load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="admin-redemptions-module">
    <div class="admin-redemption-toolbar">
      <ElButton type="primary" @click="creating = true"><IconPlus />生成兑换码</ElButton>
    </div>
    <section class="admin-panel">
      <StudioForm class="admin-redemption-filters" @submit="filter">
        <ElFormItem label="搜索"
          ><ElInput
            v-model="searchDraft"
            :prefix-icon="IconSearch"
            placeholder="批次备注或兑换账号"
            clearable
            :maxlength="200"
        /></ElFormItem>
        <StudioSelect
          v-model="statusDraft"
          label="兑换状态"
          :empty-values="[null, undefined]"
          :options="[
            { value: '', label: '全部状态' },
            ...Object.entries(codeStatusLabels).map(([value, label]) => ({ value, label })),
          ]"
        />
        <div class="admin-filter-buttons">
          <ElButton type="primary" native-type="submit">筛选</ElButton
          ><ElButton @click="reset">重置</ElButton>
        </div>
      </StudioForm>
      <ElAlert v-if="error" :title="error" type="error" :closable="false" show-icon
        ><ElButton @click="load">重新加载</ElButton></ElAlert
      >
      <div v-if="loading && !result" role="status" class="admin-loading">正在读取兑换码…</div>
      <ElEmpty
        v-else-if="result && !result.total"
        :description="
          query || status
            ? '没有匹配的兑换码，请调整筛选条件'
            : '暂无兑换码，可在右上角生成后线下发放'
        "
        :image-size="64"
      />
      <template v-else-if="result">
        <div
          class="admin-table-scroll"
          role="region"
          aria-label="兑换码列表"
          tabindex="0"
          :aria-busy="loading"
        >
          <ElTable :data="result.items" row-key="id">
            <ElTableColumn label="兑换码 / 批次" min-width="230"
              ><template #default="{ row }"
                ><code>{{ row.masked_code }}</code>
                <p class="admin-help">
                  {{ row.note || '无备注' }} · {{ row.batch_id.slice(0, 8) }}
                </p></template
              ></ElTableColumn
            >
            <ElTableColumn label="张数" width="90"
              ><template #default="{ row }">{{ row.amount }}</template></ElTableColumn
            >
            <ElTableColumn label="状态" width="100"
              ><template #default="{ row }"
                ><ElTag
                  :type="
                    row.status === 'redeemed'
                      ? 'success'
                      : row.status === 'available'
                        ? 'info'
                        : 'warning'
                  "
                  >{{ codeStatusLabels[row.status as CodeStatus] }}</ElTag
                ></template
              ></ElTableColumn
            >
            <ElTableColumn label="兑换截止（北京时间）" min-width="195"
              ><template #default="{ row }"><StudioTime :value="row.expires_at" /></template
            ></ElTableColumn>
            <ElTableColumn label="兑换账号 / 时间" min-width="195"
              ><template #default="{ row }"
                ><span>{{ row.redeemed_by || '—' }}</span>
                <p v-if="row.redeemed_at"><StudioTime :value="row.redeemed_at" /></p></template
            ></ElTableColumn>
            <ElTableColumn label="操作" width="235" fixed="right"
              ><template #default="{ row }"
                ><div class="admin-row-actions">
                  <ElButton
                    v-if="row.status === 'available'"
                    link
                    :disabled="copying"
                    @click="copyCode(row as RedemptionCode)"
                    >复制</ElButton
                  ><ElButton link @click="openDelivery(row.batch_id)">本批次</ElButton
                  ><ElButton
                    v-if="row.status === 'available'"
                    link
                    type="danger"
                    :disabled="busy"
                    @click="revoke(row as RedemptionCode)"
                    >作废</ElButton
                  >
                </div></template
              ></ElTableColumn
            >
          </ElTable>
        </div>
        <nav class="admin-pagination" aria-label="兑换码列表分页">
          <ElPagination
            :current-page="page"
            :page-size="result.page_size"
            :total="result.total"
            layout="total, prev, pager, next"
            :pager-count="5"
            background
            @update:current-page="navigate"
          />
        </nav>
      </template>
    </section>
    <StudioDialog
      v-model="creating"
      title="生成兑换码"
      width="520px"
      :show-close="!busy"
      :close-on-press-escape="!busy"
    >
      <StudioForm
        ref="generateForm"
        :model="draft"
        :rules="rules"
        :disabled="busy"
        class="admin-redemption-form"
        @submit="generate"
      >
        <ElFormItem label="批次备注（选填）"
          ><ElInput v-model="draft.note" :maxlength="200" placeholder="如：创作者活动 · 第一批"
        /></ElFormItem>
        <div class="admin-redemption-number-fields">
          <ElFormItem label="生成数量" prop="count"
            ><ElInputNumber
              v-model="draft.count"
              :min="1"
              :max="1000"
              :precision="0"
              controls-position="right" /></ElFormItem
          ><ElFormItem label="每码张数" prop="amount"
            ><ElInputNumber
              v-model="draft.amount"
              :min="1"
              :max="1000000"
              :precision="0"
              controls-position="right"
          /></ElFormItem>
        </div>
        <ElFormItem label="兑换截止时间（北京时间）" prop="expires_at"
          ><ElDatePicker
            v-model="draft.expires_at"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            format="YYYY-MM-DD HH:mm:ss"
            placeholder="选择兑换截止时间"
        /></ElFormItem>
        <p class="admin-help">
          单次最多 1000 个，每个码仅可兑换一次。截止时间只影响兑换，到账余额永久有效。
        </p>
        <ElAlert v-if="createError" :title="createError" type="error" :closable="false" show-icon />
      </StudioForm>
      <template #footer
        ><ElButton :disabled="busy" @click="creating = false">取消</ElButton
        ><ElButton type="primary" :loading="busy" @click="generate">生成兑换码</ElButton></template
      >
    </StudioDialog>
    <StudioDialog
      :model-value="!!deliveryBatch"
      title="本批次发放"
      width="660px"
      @update:model-value="closeDelivery"
    >
      <div class="admin-redemption-delivery">
        <p v-if="deliveryLoading" role="status">正在读取可发放兑换码…</p>
        <ElAlert v-if="deliveryError" :title="deliveryError" type="error" :closable="false"
          ><ElButton v-if="!delivery && deliveryBatch" @click="openDelivery(deliveryBatch)"
            >重新加载</ElButton
          ></ElAlert
        >
        <template v-if="delivery"
          ><p>
            <strong>{{ delivery.batch.note || '无备注批次' }}</strong> · 每码
            {{ delivery.batch.amount }} 张
          </p>
          <p class="admin-help">
            本批次共 {{ delivery.batch.count }} 个码，当前可发放
            {{ delivery.codes.length }}
            个。复制和导出只包含尚未兑换、作废或过期的码，与列表分页无关。
          </p>
          <ElInput
            v-if="delivery.codes.length"
            type="textarea"
            :model-value="delivery.codes.map((code) => code.code).join('\n')"
            readonly
            :rows="9"
            aria-label="本批次可发放兑换码" /><ElEmpty
            v-else
            description="本批次没有可发放的兑换码"
            :image-size="64"
        /></template>
      </div>
      <template v-if="delivery?.codes.length" #footer
        ><ElButton @click="exportCsv">导出 CSV</ElButton
        ><ElButton
          type="primary"
          @click="copyText(delivery.codes.map((code) => code.code).join('\n'))"
          >复制本批次</ElButton
        ></template
      >
    </StudioDialog>
    <StudioDialog
      :model-value="!!singleCode"
      title="复制兑换码"
      width="520px"
      @update:model-value="singleCode = ''"
      ><p class="admin-help">可选中下方完整兑换码手动复制，请妥善保管。</p>
      <ElAlert v-if="deliveryError" :title="deliveryError" type="error" :closable="false" />
      <ElInput :model-value="singleCode" readonly aria-label="完整兑换码" /><template #footer
        ><ElButton type="primary" @click="copyText(singleCode)">复制兑换码</ElButton></template
      ></StudioDialog
    >
  </div>
</template>

<style scoped>
.admin-redemptions-module,
.admin-redemption-form,
.admin-redemption-delivery {
  display: grid;
  gap: 20px;
  min-width: 0;
}
.admin-redemption-toolbar {
  display: flex;
  justify-content: flex-end;
}
.admin-redemption-filters {
  display: grid;
  grid-template-columns: minmax(200px, 1fr) 180px auto;
  gap: 16px;
  padding: 20px;
  align-items: end;
}
.admin-redemption-number-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}
.admin-redemption-form :deep(.el-input-number),
.admin-redemption-form :deep(.el-date-editor) {
  width: 100%;
}
.admin-table-scroll code {
  font-size: 13px;
  white-space: nowrap;
}
.admin-table-scroll .admin-help {
  overflow-wrap: anywhere;
}
@media (max-width: 700px) {
  .admin-redemption-filters {
    grid-template-columns: minmax(0, 1fr);
  }
  .admin-redemption-number-fields {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
