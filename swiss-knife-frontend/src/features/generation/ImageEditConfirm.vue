<script setup lang="ts">
import { useErrorToast } from '../../shared/useErrorToast'

/** 原图编辑会建立新的修改草稿，已有输入须明确确认后才替换。 */
import LibraryDialog from '../library/components/LibraryDialog.vue'
const feedbackProps = defineProps<{ busy: boolean; error: string }>()
defineEmits<{ close: []; confirm: [] }>()

useErrorToast(() => feedbackProps.error)
</script>

<template>
  <LibraryDialog title="用这张图片开始编辑？" @close="$emit('close')">
    <div class="edit-confirm-body">
      <p>将清空当前提示词并添加编辑原图，已有参考图会保留。</p>
    </div>
    <template #footer>
      <button class="button secondary" type="button" @click="$emit('close')">取消</button>
      <button class="button primary" type="button" :disabled="busy" @click="$emit('confirm')">
        {{ busy ? '正在读取原图…' : '开始编辑' }}
      </button>
    </template>
  </LibraryDialog>
</template>

<style scoped>
.edit-confirm-body {
  padding: 22px;
  color: var(--ink);
  font-size: 14px;
  line-height: 1.8;
}
</style>
