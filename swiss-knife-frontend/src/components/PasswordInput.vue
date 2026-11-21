<script setup lang="ts">
/** 密码类输入统一支持查看；切换时不改动真实输入值。 */
import { ref, useId } from 'vue'
import { IconEye, IconEyeOff } from '@tabler/icons-vue'
defineProps<{ modelValue: string; label: string; autocomplete?: string; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const visible = ref(false),
  id = `password-${useId()}`
</script>
<template>
  <label class="password-field" :for="id"
    >{{ label
    }}<span
      ><input
        :id="id"
        :value="modelValue"
        :type="visible ? 'text' : 'password'"
        :autocomplete="autocomplete || 'new-password'"
        :disabled="disabled"
        maxlength="256"
        @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)" /><button
        type="button"
        :aria-label="`${visible ? '隐藏' : '显示'}${label}`"
        :aria-pressed="visible"
        :aria-controls="id"
        @click="visible = !visible"
      >
        <component :is="visible ? IconEyeOff : IconEye" /></button></span
  ></label>
</template>
<style scoped>
.password-field {
  display: grid;
  gap: 9px;
  font-size: 14px;
}
.password-field > span {
  display: flex;
  align-items: center;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--white);
}
.password-field input {
  min-width: 0;
  flex: 1;
  padding: 12px;
  border: 0;
  background: transparent;
  border-radius: 9px;
}
.password-field button {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--muted);
}
.password-field > span:focus-within {
  border-color: var(--focus-border);
}
</style>
