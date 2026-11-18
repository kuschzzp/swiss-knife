<script setup lang="ts">
/** 配方保存弹窗的展示与焦点边界；保存事务交给 useRecipeSave 组织。 */
import { onMounted, onUnmounted, ref } from 'vue'
import { IconBookmark, IconX } from '@tabler/icons-vue'
import type { Job } from '../../domain/types'
import { useStudio } from '../../studio'
import { useRecipeSave } from './useRecipeSave'
import StudioCheck from '../../components/StudioCheck.vue'

const props = defineProps<{ job?: Job | null }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const { name, keepReference, busy, error, referenceCount, missingAssetCount, save } = useRecipeSave(
  useStudio(),
  () => props.job,
  () => emit('saved'),
)
const dialog = ref<HTMLDialogElement>()
let opener: HTMLElement | null = null
function close() {
  if (!busy.value) emit('close')
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  dialog.value?.showModal()
})
onUnmounted(() => {
  dialog.value?.close()
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <dialog
    ref="dialog"
    class="recipe-dialog"
    aria-labelledby="recipe-save-title"
    @cancel.prevent="close"
  >
    <form @submit.prevent="save">
      <header>
        <h2 id="recipe-save-title"><IconBookmark />保存创作配方</h2>
        <button
          class="icon-button"
          type="button"
          aria-label="关闭配方保存"
          :disabled="busy"
          @click="close"
        >
          <IconX />
        </button>
      </header>
      <fieldset :disabled="busy">
        <label for="recipe-name">配方名称</label
        ><input
          id="recipe-name"
          v-model="name"
          maxlength="100"
          placeholder="例如：秋日人像 · 柔光"
          autofocus
        />
        <p>保存提示词和画图设置，下次可以直接套用。配方不会随七天生成记录一起清理。</p>
        <StudioCheck v-if="referenceCount && missingAssetCount" v-model="keepReference"
          >同时保存全部 {{ referenceCount }} 张参考图</StudioCheck
        >
        <p v-if="referenceCount && !keepReference" class="recipe-note">
          仅保存文字与设置，再次套用时需重新添加全部 {{ referenceCount }} 张参考图。
        </p>
        <p v-if="referenceCount && keepReference" class="recipe-note">
          参考图按当前顺序关联到配方，只有你自己可以读取。
        </p>
        <p v-if="job?.has_reference" class="recipe-note">
          历史任务的临时参考图不随配方保存，再次使用时需要重新上传。
        </p>
        <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>
      </fieldset>
      <footer>
        <button class="button secondary" type="button" :disabled="busy" @click="close">取消</button
        ><button class="button primary" type="submit" :disabled="busy">
          {{ busy ? '正在保存…' : '保存配方' }}
        </button>
      </footer>
    </form>
  </dialog>
</template>

<style scoped>
.recipe-dialog {
  width: min(480px, calc(100vw - 28px));
  max-height: calc(100dvh - 32px);
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 20px;
  color: var(--ink);
  background: white;
  box-shadow: 0 24px 70px #18294126;
  overflow: hidden;
}
/* 短屏只滚动配方内容，名称较长或保存报错时主操作仍保持可见。 */
.recipe-dialog form {
  display: flex;
  flex-direction: column;
  max-height: calc(100dvh - 34px);
  min-height: 0;
}
.recipe-dialog::backdrop {
  background: #15213e55;
  backdrop-filter: blur(3px);
}
.recipe-dialog header,
.recipe-dialog footer {
  flex: none;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 18px 22px;
}
.recipe-dialog header {
  border-bottom: 1px solid var(--line);
}
.recipe-dialog header h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
}
.recipe-dialog h2 svg {
  color: var(--blue);
}
.recipe-dialog fieldset {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  display: grid;
  gap: 14px;
  padding: 22px;
  border: 0;
  min-width: 0;
}
.recipe-dialog label {
  font-size: 13px;
  font-weight: 550;
}
.recipe-dialog input {
  width: 100%;
  min-height: 44px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
  color: var(--ink);
}
.recipe-dialog input:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 2px;
}
.recipe-dialog p {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}
.recipe-dialog .recipe-note {
  padding: 10px 12px;
  background: var(--blue-tint);
  border-radius: 10px;
}
.recipe-dialog footer {
  justify-content: flex-end;
  border-top: 1px solid var(--line);
}
@media (max-width: 540px) {
  .recipe-dialog input {
    font-size: 16px;
  }
}
</style>
