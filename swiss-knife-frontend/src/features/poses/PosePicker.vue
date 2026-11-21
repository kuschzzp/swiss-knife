<script setup lang="ts">
import { useErrorToast } from '../../shared/useErrorToast'

/** 工作台姿势选择弹窗；导出为一张独立参考图，统一工作台负责追加和数量校验。 */
import { ref } from 'vue'
import { IconMaximize, IconMinimize } from '@tabler/icons-vue'
import LibraryDialog from '../library/components/LibraryDialog.vue'
import PoseEditor from './PoseEditor.vue'
const feedbackProps = defineProps<{ hasReference?: boolean; externalError?: string }>()
const emit = defineEmits<{ select: [file: File, description: string]; close: [] }>()
const editor = ref<InstanceType<typeof PoseEditor>>(),
  busy = ref(false),
  error = ref(''),
  fullscreen = ref(false)
/** 不隐式持久化姿势文件或消耗生成额度，选择事件签名保持向后兼容。 */
async function apply() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const value = await editor.value?.createFile()
    if (value) emit('select', value.file, value.description)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '参考图准备失败，请重试。'
  } finally {
    busy.value = false
  }
}

useErrorToast(error)
useErrorToast(() => feedbackProps.externalError)
</script>
<template>
  <LibraryDialog
    class="pose-picker-dialog"
    title="为人物选择姿势"
    wide
    :fullscreen="fullscreen"
    :busy="busy"
    @close="emit('close')"
  >
    <template #header-actions>
      <button
        class="button secondary pose-expand-button"
        type="button"
        :aria-pressed="fullscreen"
        :disabled="busy"
        @click="fullscreen = !fullscreen"
      >
        <IconMinimize v-if="fullscreen" /><IconMaximize v-else />
        {{ fullscreen ? '还原窗口' : '放大编辑' }}
      </button>
    </template>
    <div class="pose-picker">
      <PoseEditor ref="editor" studio />
    </div>
    <template #footer>
      <div class="pose-picker-footer">
        <div class="pose-picker-actions">
          <span class="pose-picker-note">追加为姿势参考，保留其他参考图</span>
          <button class="button secondary" type="button" :disabled="busy" @click="emit('close')">
            取消
          </button>
          <button class="button primary" type="button" :disabled="busy" @click="apply">
            {{ busy ? '正在准备参考图…' : '将姿势用于创作' }}
          </button>
        </div>
      </div>
    </template>
  </LibraryDialog>
</template>
<style scoped>
/* 弹窗只负责分配可用高度，画布和侧栏各自在工作区内响应尺寸变化。 */
.pose-picker-dialog:not(.library-dialog-fullscreen) {
  height: min(900px, calc(100dvh - 32px));
}
.pose-picker-dialog :deep(.library-dialog-content) {
  display: flex;
  flex: 1;
  overflow: hidden;
}
.pose-picker-dialog :deep(.library-dialog-footer) {
  display: block;
  padding: 0;
}
.pose-picker {
  display: flex;
  flex: 1;
  min-width: 0;
  min-height: 0;
  padding: 18px 20px;
  container: pose-workspace / inline-size;
}
.pose-expand-button {
  min-height: 34px;
  padding: 6px 10px;
  font-size: 13px;
  white-space: nowrap;
}
.pose-expand-button svg {
  width: 16px;
  height: 16px;
}
.pose-picker-footer {
  display: grid;
  gap: 10px;
  padding: 14px 20px max(14px, env(safe-area-inset-bottom));
}
.pose-picker-footer .inline-message {
  margin: 0;
}
.pose-picker-confirm {
  font-size: 14px;
  line-height: 1.7;
  color: var(--muted);
}
.pose-picker-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}
.pose-picker-note {
  margin-right: auto;
  font-size: 13px;
  color: var(--muted);
}
@media (max-width: 620px) {
  .pose-picker-dialog:not(.library-dialog-fullscreen) {
    height: calc(100dvh - 16px);
  }
  .pose-picker {
    padding: 10px;
  }
  .pose-picker-footer {
    gap: 8px;
    padding: 10px 12px max(10px, env(safe-area-inset-bottom));
  }
  .pose-picker-actions .button {
    min-height: 40px;
    font-size: 14px;
  }
  .pose-picker-note {
    display: none;
  }
  .pose-picker-actions .primary {
    flex: 1;
  }
  .pose-expand-button {
    font-size: 12px;
    padding-inline: 7px;
  }
}
/* 短屏手机让正文承接滚动，底部确认仍由弹窗固定，避免把三维画布挤成窄条。 */
@media (max-width: 620px) and (max-height: 660px) {
  .pose-picker-dialog :deep(.library-dialog-content) {
    display: block;
    overflow-y: auto;
  }
  .pose-picker {
    min-height: 100%;
  }
}
</style>
