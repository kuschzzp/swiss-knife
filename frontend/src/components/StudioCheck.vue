<script setup lang="ts">
/**
 * 统一复选控件：保留原生 checkbox 的键盘、表单与读屏行为，装饰图形不参与语义。
 */
import { IconCheck } from '@tabler/icons-vue'

const model = defineModel<boolean>({ required: true })
defineProps<{ disabled?: boolean }>()
</script>

<template>
  <label class="studio-check" :class="{ 'studio-check-disabled': disabled }">
    <input v-model="model" type="checkbox" :disabled="disabled" />
    <span class="studio-check-box" aria-hidden="true"><IconCheck /></span>
    <span><slot /></span>
  </label>
</template>

<style scoped>
.studio-check {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  width: fit-content;
  color: var(--ink, #18181b);
  font-size: 13px;
  font-weight: 590;
  cursor: pointer;
}
.studio-check input {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: 0;
  opacity: 0;
}
.studio-check-box {
  display: grid;
  place-items: center;
  flex: 0 0 18px;
  height: 18px;
  border: 1px solid #d4d4d8;
  border-radius: 5px;
  color: #fff;
  background: #fff;
  transition:
    border-color 0.16s,
    background-color 0.16s,
    box-shadow 0.16s;
}
.studio-check-box svg {
  width: 13px;
  height: 13px;
  opacity: 0;
}
.studio-check:hover .studio-check-box {
  border-color: var(--blue);
}
.studio-check input:checked + .studio-check-box {
  border-color: var(--blue);
  background: var(--blue);
}
.studio-check input:checked + .studio-check-box svg {
  opacity: 1;
}
.studio-check input:focus-visible + .studio-check-box {
  outline: 2px solid var(--blue);
  outline-offset: 2px;
}
.studio-check-disabled {
  opacity: 0.58;
  cursor: not-allowed;
}
@media (prefers-reduced-motion: reduce) {
  .studio-check-box {
    transition: none;
  }
}
</style>
