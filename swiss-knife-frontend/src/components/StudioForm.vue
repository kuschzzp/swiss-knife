<script setup lang="ts">
/** 全站 ElForm 入口：一条顶部校验提示、字段错误状态与焦点定位，禁止原生校验气泡。 */
import { nextTick, ref } from 'vue'
import type { FormInstance } from 'element-plus'
import { firstFormError } from '../shared/form'
import { toastError } from '../shared/toasts'

defineOptions({ inheritAttrs: false })
const emit = defineEmits<{ submit: [event: SubmitEvent]; invalid: [] }>()
const form = ref<FormInstance>()
async function validate(fields?: string | string[]) {
  if (!form.value) return false
  form.value.clearValidate()
  try {
    if (fields) await form.value.validateField(fields)
    else await form.value.validate()
    return true
  } catch (errors) {
    emit('invalid')
    await nextTick()
    const root = form.value.$el as HTMLElement
    const field = root.querySelector<HTMLElement>('.el-form-item.is-error')
    field?.scrollIntoView({ block: 'nearest' })
    const editable =
      field &&
      [
        ...field.querySelectorAll<HTMLElement>(
          'input:not(:disabled), textarea:not(:disabled), [contenteditable="true"]',
        ),
      ].find((control) => control.getClientRects().length)
    const fallback = field?.querySelector<HTMLElement>('button:not(:disabled), [tabindex="0"]')
    ;(editable || fallback)?.focus()
    toastError(firstFormError(errors))
    return false
  }
}
defineExpose({
  validate,
  clearValidate: (fields?: string | string[]) => form.value?.clearValidate(fields),
})
</script>

<template>
  <ElForm
    ref="form"
    v-bind="$attrs"
    class="studio-form"
    label-position="top"
    hide-required-asterisk
    :show-message="false"
    :validate-on-rule-change="false"
    novalidate
    @submit.prevent="emit('submit', $event)"
  >
    <slot />
  </ElForm>
</template>
