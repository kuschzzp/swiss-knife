<script setup lang="ts">
/** 失败详情由用户查看时进入顶部消息，正文只保留查看和复制操作。 */
import { computed } from 'vue'
import { IconAlertCircle, IconCopy } from '@tabler/icons-vue'
import { toastError, toastSuccess } from '../shared/toasts'
const props = defineProps<{ error?: string | null }>()
const message = computed(
  () =>
    props.error?.trim() || '服务未提供具体失败原因，请重新生成；若仍失败，请联系管理员检查渠道。',
)
async function copyReason() {
  try {
    await navigator.clipboard.writeText(message.value)
    toastSuccess('失败原因已复制。')
  } catch {
    toastError('浏览器未允许复制。请点击查看失败原因后手动复制。')
  }
}
</script>
<template>
  <div class="job-failure-actions" role="group" aria-label="失败原因操作">
    <ElButton link class="studio-action text-button" @click="toastError(message)">
      <IconAlertCircle />查看失败原因</ElButton
    ><ElButton link class="studio-action text-button" @click="copyReason"
      ><IconCopy />复制原因</ElButton
    >
  </div>
</template>
<style scoped>
.job-failure-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 12px;
  padding-block: 8px;
}
</style>
