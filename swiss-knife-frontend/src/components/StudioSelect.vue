<script setup lang="ts">
/** Element Plus 选择器适配：保留既有值类型、标签和禁用选项契约。 */
import { computed } from 'vue'
type Value = string | number
defineOptions({ inheritAttrs: false })
const props = withDefaults(
  defineProps<{
    modelValue: Value
    options: { value: Value; label: string; disabled?: boolean }[]
    label?: string
    id?: string
    placeholder?: string
    disabled?: boolean
    filterable?: boolean
  }>(),
  { placeholder: '请选择', filterable: undefined },
)
const emit = defineEmits<{ 'update:modelValue': [value: Value] }>()
const unavailable = computed(
  () => props.disabled || !props.options.some((option) => !option.disabled),
)
</script>

<template>
  <ElSelect
    v-bind="$attrs"
    :id="id"
    class="studio-select"
    :model-value="modelValue"
    :aria-label="label"
    :placeholder="placeholder"
    :disabled="unavailable"
    :filterable="filterable ?? options.length > 8"
    popper-class="studio-select-menu"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <ElOption
      v-for="option in options"
      :key="option.value"
      :label="option.label"
      :value="option.value"
      :disabled="option.disabled"
    />
  </ElSelect>
</template>
