<script setup lang="ts">
import { useErrorToast } from '../../shared/useErrorToast'

/** 配方保存弹窗的展示与焦点边界；保存事务交给 useRecipeSave 组织。 */
import { onMounted, onUnmounted, ref } from 'vue'
import { IconBookmark } from '@tabler/icons-vue'
import type { Job } from '../../domain/types'
import { useStudio } from '../../studio'
import { useRecipeSave } from './useRecipeSave'
import StudioCheck from '../../components/StudioCheck.vue'
import StudioDialog from '../../components/StudioDialog.vue'
import { fieldRule, textError } from '../../shared/form'
import type { StudioFormHandle } from '../../shared/form'

const props = defineProps<{ job?: Job | null }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { name, keepReference, busy, error, referenceCount, missingAssetCount, save } = useRecipeSave(
  useStudio(),
  () => props.job,
  () => emit('saved'),
)
const visible = ref(false)
const form = ref<StudioFormHandle>()
const rules = { name: fieldRule((value) => textError(value, '配方名称', 100)) }
async function submit() {
  if (busy.value || !(await form.value?.validate())) return
  await save()
}
let opener: HTMLElement | null = null
function close() {
  if (!busy.value) {
    visible.value = false
    emit('close')
  }
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  visible.value = true
})
onUnmounted(() => {
  if (opener?.isConnected) opener.focus()
})

useErrorToast(error)
</script>

<template>
  <StudioDialog
    append-to-body
    aria-labelledby="recipe-save-title"
    v-model="visible"
    width="480px"
    align-center
    :show-close="!busy"
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    @close="emit('close')"
  >
    <template #header>
      <h2 id="recipe-save-title" class="recipe-dialog-title"><IconBookmark />保存创作配方</h2>
    </template>
    <StudioForm
      ref="form"
      :model="{ name }"
      :rules="rules"
      class="recipe-dialog-form"
      @submit="submit"
    >
      <fieldset :disabled="busy" class="recipe-dialog-fieldset">
        <ElFormItem label="配方名称" prop="name">
          <ElInput
            id="recipe-name"
            v-model="name"
            maxlength="100"
            placeholder="例如：秋日人像 · 柔光"
            autofocus
          />
        </ElFormItem>
        <p>配方长期保留，不随生成记录清理。</p>
        <StudioCheck v-if="referenceCount && missingAssetCount" v-model="keepReference"
          >同时保存全部 {{ referenceCount }} 张参考图</StudioCheck
        >
        <p v-if="referenceCount && !keepReference" class="recipe-note">
          再次套用时可以直接使用提示词，或重新添加 {{ referenceCount }} 张参考图。
        </p>
        <p v-if="job?.has_reference" class="recipe-note">
          历史任务的临时参考图不随配方保存；需要参考效果时可重新上传。
        </p>
      </fieldset>
    </StudioForm>
    <template #footer>
      <ElButton :disabled="busy" @click="close">取消</ElButton>
      <ElButton type="primary" :loading="busy" @click="submit">
        {{ busy ? '正在保存…' : '保存配方' }}
      </ElButton>
    </template>
  </StudioDialog>
</template>

<style scoped>
.recipe-dialog-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
}
.recipe-dialog-title svg {
  color: var(--accent);
}
.recipe-dialog-form {
  min-width: 0;
}
.recipe-dialog-fieldset {
  display: grid;
  gap: 14px;
  border: 0;
  min-width: 0;
}
.recipe-dialog-fieldset label {
  font-size: 14px;
  font-weight: 550;
}
.recipe-dialog-fieldset p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
}
.recipe-note {
  padding: 10px 12px;
  background: var(--accent-tint);
  border-radius: 10px;
}
</style>
