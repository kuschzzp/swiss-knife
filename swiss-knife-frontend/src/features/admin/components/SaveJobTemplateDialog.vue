<script setup lang="ts">
import { onMounted, onScopeDispose, reactive, ref } from 'vue'
import type { AdminJob, AdminTemplate } from '../types'
import { adminApi } from '../service'
import { useStudio } from '../../../studio'
import StudioDialog from '../../../components/StudioDialog.vue'
import { fieldRule, textError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import { toastSuccess } from '../../../shared/toasts'

const props = defineProps<{ job: AdminJob }>()
const emit = defineEmits<{ close: []; saved: [template: AdminTemplate] }>()
const studio = useStudio()
const visible = ref(false),
  busy = ref(false),
  error = ref('')
const form = ref<StudioFormHandle>()
const draft = reactive({
  name: props.job.prompt.slice(0, 30),
  category: '精选创作',
  prompt: props.job.prompt,
})
const rules = {
  name: fieldRule((value) => textError(value, '模板名称', 100)),
  category: fieldRule((value) => textError(value, '分类', 40)),
  prompt: fieldRule((value) => textError(value, '提示词', 32000)),
}
let active = true
onMounted(() => {
  visible.value = true
})
onScopeDispose(() => {
  active = false
})
async function save() {
  if (busy.value || !(await form.value?.validate())) return
  if (busy.value) return
  busy.value = true
  error.value = ''
  const identity = studio.identityVersion()
  try {
    const template = await adminApi<AdminTemplate>(`jobs/${props.job.id}/template/`, 'POST', {
      ...draft,
    })
    if (active && identity === studio.identityVersion()) {
      toastSuccess('公共模板已保存，所有用户均可在素材库查看和使用。')
      emit('saved', template)
    }
  } catch (cause) {
    if (active && identity === studio.identityVersion()) {
      studio.handleUnauthorized(cause, false)
      error.value = (cause as Error).message
    }
  } finally {
    if (active) busy.value = false
  }
}
</script>

<template>
  <StudioDialog
    v-model="visible"
    title="保存为公共提示词模板"
    width="640px"
    append-to-body
    align-center
    :show-close="!busy"
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    @close="emit('close')"
  >
    <div class="job-template-form">
      <ElAlert type="warning" :closable="false" show-icon title="发布后所有用户都能查看和使用">
        将公开提示词、全部 {{ job.images.length }} 张生成图{{
          job.has_reference
            ? `，以及 ${job.reference_count ?? 1} 张原始参考图（保持原顺序）`
            : '；此任务未使用参考图'
        }}。图片会独立长期保存，请确认内容适合公开。
      </ElAlert>
      <ElAlert v-if="error" :title="error" type="error" :closable="false" show-icon />
      <StudioForm
        id="job-template-form"
        ref="form"
        :model="draft"
        :rules="rules"
        :disabled="busy"
        @submit="save"
      >
        <ElFormItem label="模板名称" prop="name"
          ><ElInput v-model="draft.name" maxlength="100" autofocus
        /></ElFormItem>
        <ElFormItem label="分类" prop="category"
          ><ElInput v-model="draft.category" maxlength="40"
        /></ElFormItem>
        <ElFormItem label="提示词" prop="prompt"
          ><ElInput v-model="draft.prompt" type="textarea" :rows="8" maxlength="32000"
        /></ElFormItem>
      </StudioForm>
    </div>
    <template #footer>
      <ElButton :disabled="busy" @click="visible = false">取消</ElButton>
      <ElButton type="primary" :loading="busy" @click="save">保存并公开</ElButton>
    </template>
  </StudioDialog>
</template>

<style scoped>
.job-template-form {
  display: grid;
  gap: 18px;
  min-width: 0;
}
</style>
