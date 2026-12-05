<script setup lang="ts">
/** 全站模态弹窗入口；Element Plus 负责遮罩、焦点与嵌套层级，正文统一独立滚动。 */
import { ElDialog } from 'element-plus'

defineOptions({ inheritAttrs: false })
const visible = defineModel<boolean>({ default: false })
</script>

<template>
  <ElDialog
    v-model="visible"
    append-to-body
    align-center
    destroy-on-close
    :close-on-click-modal="false"
    v-bind="$attrs"
    class="studio-dialog"
  >
    <template v-if="$slots.header" #header="scope">
      <slot name="header" v-bind="scope" />
    </template>
    <slot />
    <template v-if="$slots.footer" #footer>
      <slot name="footer" />
    </template>
  </ElDialog>
</template>
