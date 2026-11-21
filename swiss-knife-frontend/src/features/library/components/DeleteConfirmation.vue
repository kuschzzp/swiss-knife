<script setup lang="ts">
import { useErrorToast } from '../../../shared/useErrorToast'

/** 素材与配方共用的删除确认视图；等待服务端完成时禁止重复提交和关闭。 */
import LibraryDialog from './LibraryDialog.vue'
const feedbackProps = defineProps<{
  name: string
  description: string
  busy: boolean
  error?: string
}>()
const emit = defineEmits<{ close: []; confirm: [] }>()

useErrorToast(() => feedbackProps.error)
</script>
<template>
  <LibraryDialog :title="`删除「${name}」`" :busy="busy" @close="emit('close')"
    ><div class="library-delete">
      <p>{{ description }}</p>
    </div>
    <template #footer>
      <div class="library-delete-actions">
        <button class="button secondary" type="button" :disabled="busy" @click="emit('close')">
          取消</button
        ><button
          class="button library-delete-button"
          type="button"
          :disabled="busy"
          @click="emit('confirm')"
        >
          {{ busy ? '正在删除…' : '确认删除' }}
        </button>
      </div>
    </template></LibraryDialog
  >
</template>
<style scoped>
.library-delete {
  padding: 24px;
}
.library-delete > p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.8;
}
.library-delete-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.library-delete-button {
  color: #fff;
  background: #c9455d;
  border-color: #c9455d;
}
.library-delete-button:hover:not(:disabled) {
  background: #b73750;
}
.library-delete .library-delete-error {
  color: #af344e;
  background: #fff3f5;
  padding: 10px 12px;
  border-radius: 8px;
  margin-top: 12px;
}
</style>
