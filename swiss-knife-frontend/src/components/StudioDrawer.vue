<script setup lang="ts">
/** 抽屉沿用与 StudioDialog 相同的头尾固定、正文滚动规则。 */
import { ElDrawer } from 'element-plus'

defineOptions({ inheritAttrs: false })
const visible = defineModel<boolean>({ default: false })
</script>

<template>
  <ElDrawer
    v-model="visible"
    append-to-body
    destroy-on-close
    :close-on-click-modal="false"
    v-bind="$attrs"
    class="studio-drawer"
  >
    <template v-if="$slots.header" #header="scope">
      <slot name="header" v-bind="scope" />
    </template>
    <slot />
    <template v-if="$slots.footer" #footer>
      <slot name="footer" />
    </template>
  </ElDrawer>
</template>
