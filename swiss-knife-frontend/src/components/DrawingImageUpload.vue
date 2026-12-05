<script setup lang="ts">
/** 本地附件选择：不自动请求服务端，校验通过后才替换弹窗里的文件草稿。 */
import { ref } from 'vue'
import type { UploadFile, UploadInstance } from 'element-plus'
import { IconFileDescription, IconUpload, IconX } from '@tabler/icons-vue'
import { validateMaskMarkup } from '../features/generation/references'
import { toastError } from '../shared/toasts'

const props = defineProps<{
  kind: 'mask' | 'markup'
  file: File | null
  disabled: boolean
  disabledReason: string
}>()
const emit = defineEmits<{ change: [file: File | null] }>()
const upload = ref<UploadInstance>()
const label = props.kind === 'mask' ? '遮罩图' : '标记图'
const limit = props.kind === 'mask' ? 4 : 20

function pick(file: UploadFile) {
  const raw = file.raw
  upload.value?.clearFiles()
  if (!raw || props.disabled) return
  const problem = validateMaskMarkup(
    props.kind === 'mask' ? raw : null,
    props.kind === 'markup' ? raw : null,
  )
  if (problem) {
    toastError(problem)
    return
  }
  emit('change', raw)
}
</script>

<template>
  <div class="drawing-upload-field">
    <span class="drawing-upload-label">{{ label }}</span>
    <ElUpload
      ref="upload"
      class="drawing-upload"
      drag
      accept="image/png"
      :auto-upload="false"
      :show-file-list="false"
      :multiple="false"
      :disabled="disabled"
      :aria-label="`${file ? '替换' : '上传'}${label}`"
      :on-change="pick"
    >
      <IconUpload aria-hidden="true" />
      <span>{{ file ? `点击替换${label}` : `点击上传${label}或拖入图片` }}</span>
      <small>PNG · 最大 {{ limit }} MB</small>
    </ElUpload>
    <div v-if="file" class="drawing-upload-file">
      <IconFileDescription aria-hidden="true" />
      <span :title="file.name">{{ file.name }}</span>
      <ElButton link :aria-label="`移除${label}`" @click="emit('change', null)">
        <IconX aria-hidden="true" />
      </ElButton>
    </div>
    <p v-if="disabled" class="drawing-upload-hint">{{ disabledReason }}</p>
  </div>
</template>

<style scoped>
.drawing-upload-field {
  display: grid;
  align-content: start;
  gap: 8px;
  min-width: 0;
}
.drawing-upload-label {
  color: var(--ink);
  font-size: 13px;
  font-weight: 550;
}
.drawing-upload :deep(.el-upload) {
  display: block;
  width: 100%;
  border-radius: var(--control-radius);
}
.drawing-upload :deep(.el-upload-dragger) {
  display: grid;
  justify-items: center;
  gap: 5px;
  padding: 16px 10px;
  background: var(--white);
  font-size: 12px;
  line-height: 1.5;
}
.drawing-upload :deep(.el-upload.is-disabled .el-upload-dragger) {
  border-color: var(--line);
  color: var(--muted);
  background: var(--panel);
  cursor: not-allowed;
}
.drawing-upload svg {
  width: 19px;
  height: 19px;
  color: var(--muted);
}
.drawing-upload small,
.drawing-upload-hint {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.5;
}
.drawing-upload-file {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 12px;
}
.drawing-upload-file > svg {
  flex: none;
  width: 16px;
  height: 16px;
  color: var(--muted);
}
.drawing-upload-file > span {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.drawing-upload-file .el-button {
  flex: none;
  width: 28px;
  height: 28px;
}
.drawing-upload-file .el-button svg {
  width: 15px;
  height: 15px;
}
</style>
