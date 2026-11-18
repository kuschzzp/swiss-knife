<script setup lang="ts">
/** 原图编辑会建立新的修改草稿，已有输入须明确确认后才替换。 */
import LibraryDialog from '../library/components/LibraryDialog.vue'
defineProps<{ busy: boolean; error: string }>()
defineEmits<{ close: []; confirm: [] }>()
</script>

<template>
  <LibraryDialog title="用这张图片开始编辑？" @close="$emit('close')">
    <div class="edit-confirm-body">
      <p>将清空当前提示词并添加编辑原图，已有参考图会保留。</p>
      <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>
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
  color: var(--muted);
  font-size: 13px;
  line-height: 1.8;
}
</style>
