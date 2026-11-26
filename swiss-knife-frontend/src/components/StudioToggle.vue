<script setup lang="ts">
/**
 * 统一开关控件：保留原生 checkbox 的键盘、表单与读屏行为，装饰图形不参与语义。
 * 用于单一开关场景（启用/停用）；多选场景请继续使用 StudioCheck。
 */
const model = defineModel<boolean>({ required: true })
defineProps<{ disabled?: boolean }>()
</script>

<template>
  <label class="studio-toggle" :class="{ 'studio-toggle-disabled': disabled }">
    <input v-model="model" type="checkbox" :disabled="disabled" />
    <span class="studio-toggle-track" aria-hidden="true"><i /></span>
    <span><slot /></span>
  </label>
</template>

<style scoped>
.studio-toggle {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-height: 40px;
  width: fit-content;
  color: var(--ink);
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
}
.studio-toggle input {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: 0;
  opacity: 0;
}
.studio-toggle-track {
  display: block;
  flex: 0 0 38px;
  width: 38px;
  height: 22px;
  padding: 3px;
  border-radius: 999px;
  background: #d9dfe1;
  transition: background-color 0.16s;
}
.studio-toggle-track i {
  display: block;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--white);
  box-shadow: 0 1px 2px rgb(17 23 25 / 15%);
  transition: transform 0.16s var(--motion-ease);
}
.studio-toggle:hover .studio-toggle-track {
  background: #ccd5d8;
}
.studio-toggle input:checked + .studio-toggle-track {
  background: var(--accent);
}
.studio-toggle input:checked + .studio-toggle-track i {
  transform: translateX(16px);
}
.studio-toggle:hover input:checked + .studio-toggle-track {
  background: #31627a;
}
.studio-toggle input:focus-visible ~ span:last-child {
  color: var(--accent);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.studio-toggle-disabled {
  opacity: 0.58;
  cursor: not-allowed;
}
@media (prefers-reduced-motion: reduce) {
  .studio-toggle-track,
  .studio-toggle-track i {
    transition: none;
  }
}
</style>
