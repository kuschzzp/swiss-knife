<script setup lang="ts">
/** 开关的可见文字同时作为无障碍名称，保留原布尔值接口。 */
import { useId } from 'vue'
const model = defineModel<boolean>({ required: true })
defineProps<{ disabled?: boolean }>()
const labelId = `studio-toggle-${useId()}`
</script>
<template>
  <label class="studio-toggle" :for="`${labelId}-input`">
    <ElSwitch
      :id="`${labelId}-input`"
      v-model="model"
      :disabled="disabled"
      @keydown.space.prevent="!disabled && !$event.repeat && (model = !model)"
    />
    <span :id="labelId"><slot /></span>
  </label>
</template>
