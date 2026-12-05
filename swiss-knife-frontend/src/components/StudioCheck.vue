<script setup lang="ts">
/** 保留布尔值与默认插槽接口，统一使用 Element Plus 复选框。 */
const model = defineModel<boolean>({ required: true })
defineProps<{ disabled?: boolean }>()
</script>
<template>
  <ElCheckbox v-model="model" class="studio-check" :disabled="disabled"><slot /></ElCheckbox>
</template>
