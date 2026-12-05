<script setup lang="ts">
/** 账户安全表单共用 Element Plus 密码输入，保持外部字符串契约。 */
import { useId } from 'vue'
defineProps<{ modelValue: string; label: string; autocomplete?: string; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const id = `password-${useId()}`
</script>
<template>
  <label class="password-field" :for="id"
    >{{ label }}
    <ElInput
      :id="id"
      :model-value="modelValue"
      type="password"
      show-password
      :autocomplete="autocomplete || 'new-password'"
      :disabled="disabled"
      maxlength="256"
      @update:model-value="emit('update:modelValue', $event)"
    />
  </label>
</template>
<style scoped>
.password-field {
  display: grid;
  gap: 9px;
  font-size: 14px;
}
</style>
