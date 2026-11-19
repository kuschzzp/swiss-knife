<script setup lang="ts">
/** 任务失败统一展示服务端已脱敏的完整原因；作为普通文本呈现，绝不解释上游HTML。 */
import { computed, ref, watch } from 'vue'
import { IconAlertCircle, IconCheck, IconCopy } from '@tabler/icons-vue'

const props = defineProps<{ error?: string | null }>()
const message = computed(
  () =>
    props.error?.trim() || '服务未提供具体失败原因，请重新生成；若仍失败，请联系管理员检查渠道。',
)
const copied = ref(false)
const copyError = ref('')
watch(message, () => {
  copied.value = false
  copyError.value = ''
})

async function copyReason() {
  const value = message.value
  copyError.value = ''
  try {
    if (!navigator.clipboard) throw new Error('clipboard unavailable')
    await navigator.clipboard.writeText(value)
    if (value === message.value) copied.value = true
  } catch {
    if (value === message.value) copyError.value = '无法自动复制，请选中错误文字复制。'
  }
}
</script>
<template>
  <section class="job-failure-reason" aria-label="失败原因" role="status">
    <header>
      <strong><IconAlertCircle aria-hidden="true" />失败原因</strong>
      <button
        type="button"
        :aria-label="copied ? '失败原因已复制' : '复制失败原因'"
        @click="copyReason"
      >
        <component :is="copied ? IconCheck : IconCopy" aria-hidden="true" />{{
          copied ? '已复制' : '复制'
        }}
      </button>
    </header>
    <p class="job-failure-reason-text">{{ message }}</p>
    <p v-if="copyError" class="job-failure-copy-error" role="alert">{{ copyError }}</p>
  </section>
</template>
<style scoped>
.job-failure-reason {
  width: 100%;
  max-width: 680px;
  margin-top: 10px;
  padding: 12px 14px;
  border: 1px solid #f2d2d9;
  border-radius: 10px;
  background: #fff5f6;
  color: #a6364c;
  text-align: left;
}
.job-failure-reason header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 8px;
}
.job-failure-reason strong {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 650;
}
.job-failure-reason strong svg {
  width: 16px;
  height: 16px;
}
.job-failure-reason button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: none;
  padding: 4px 7px;
  border: 1px solid #edcbd3;
  border-radius: var(--button-small-radius);
  background: #fff;
  color: inherit;
  font-size: 11px;
}
.job-failure-reason button:hover {
  background: #ffecef;
  border-color: #d9a6b2;
}
.job-failure-reason button svg {
  width: 13px;
  height: 13px;
}
.job-failure-reason .job-failure-reason-text {
  max-width: none;
  margin: 0;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
  user-select: text;
}
.job-failure-copy-error {
  margin-top: 8px;
  font-size: 11px;
  line-height: 1.6;
}
</style>
