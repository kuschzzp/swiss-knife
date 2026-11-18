<script setup lang="ts">
/** 详情操作放在对话框固定底栏，长图与长文不会将按钮推离视口。 */
import { IconArrowRight } from '@tabler/icons-vue'
import type { ApplyMode } from '../types'
withDefaults(defineProps<{ busy?: boolean; overwrites?: boolean }>(), {
  busy: false,
  overwrites: false,
})
const emit = defineEmits<{ apply: [mode: ApplyMode] }>()
</script>
<template>
  <div class="library-detail-actions">
    <span>套用后可在工作台修改内容</span>
    <button
      v-if="overwrites"
      class="button secondary"
      type="button"
      :disabled="busy"
      @click="emit('apply', 'append')"
    >
      追加到提示词
    </button>
    <button class="button primary" type="button" :disabled="busy" @click="emit('apply', 'replace')">
      {{ busy ? '正在应用…' : overwrites ? '替换并使用' : '使用这个案例' }}<IconArrowRight />
    </button>
  </div>
</template>
<style scoped>
.library-detail-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px;
}
.library-detail-actions > span {
  margin-right: auto;
  color: var(--muted);
  font-size: 11px;
}
@media (max-width: 540px) {
  .library-detail-actions > span {
    flex-basis: 100%;
  }
  .library-detail-actions > .button {
    flex: 1;
    justify-content: center;
    padding-inline: 10px;
    font-size: 12px;
  }
}
</style>
