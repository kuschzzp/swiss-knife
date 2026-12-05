<script setup lang="ts">
/** 日期字符串继续代表北京时间日历日；确认后才向业务筛选提交。 */
import { computed, nextTick, ref, useId, watch } from 'vue'
import { IconCalendar } from '@tabler/icons-vue'
import { orderedRange, rangePreset, validDate } from '../shared/dateRange'
const props = defineProps<{ start: string; end: string; disabled?: boolean }>()
const emit = defineEmits<{ 'update:start': [value: string]; 'update:end': [value: string] }>()
const value = computed(() =>
  validDate(props.start) && validDate(props.end) ? [props.start, props.end] : [],
)
const open = ref(false)
const panel = ref<HTMLElement>()
const trigger = ref<{ $el: HTMLButtonElement }>()
const panelId = `date-range-${useId()}`
const draft = ref<string[]>([])
const selecting = ref(false)
const complete = computed(
  () => !selecting.value && draft.value.length === 2 && draft.value.every(validDate),
)
watch(open, (visible) => {
  if (visible) {
    draft.value = [...value.value]
    selecting.value = false
  }
})
watch(
  () => props.disabled,
  (disabled) => {
    if (disabled) open.value = false
  },
)
function focusPanel() {
  void nextTick(() => panel.value?.focus())
}
function close() {
  open.value = false
  trigger.value?.$el.focus({ preventScroll: true })
}
const shortcuts = [
  { text: '今天', preset: 'today' },
  { text: '最近 7 天', preset: 'week' },
  { text: '最近 30 天', preset: 'month' },
  { text: '本月', preset: 'currentMonth' },
].map(({ text, preset }) => ({
  text,
  value: () =>
    rangePreset(preset as Parameters<typeof rangePreset>[0]).map((day) => {
      const [year, month, date] = day.split('-').map(Number)
      return new Date(year!, month! - 1, date!)
    }),
}))
function change(range: string[] | null) {
  if (range && !complete.value) return
  const [start, end] = range?.length === 2 ? orderedRange(range[0]!, range[1]!) : ['', '']
  emit('update:start', start)
  emit('update:end', end)
  close()
}
</script>
<template>
  <ElPopover
    v-model:visible="open"
    trigger="click"
    width="auto"
    popper-class="studio-date-menu"
    :disabled="disabled"
    :show-arrow="false"
    @after-enter="focusPanel"
  >
    <template #reference
      ><ElButton
        ref="trigger"
        class="studio-date-range"
        :disabled="disabled"
        :aria-expanded="open"
        aria-haspopup="dialog"
        :aria-controls="open ? panelId : undefined"
        aria-label="选择任务时间范围（北京时间）"
        ><IconCalendar />{{
          start || end ? `${start || '不限'} 至 ${end || '不限'}` : '选择时间范围'
        }}</ElButton
      ></template
    >
    <div
      :id="panelId"
      ref="panel"
      role="dialog"
      aria-label="选择时间范围（北京时间）"
      tabindex="-1"
      @keydown.esc.stop.prevent="close"
    >
      <ElDatePickerPanel
        v-if="open"
        v-model="draft"
        type="daterange"
        value-format="YYYY-MM-DD"
        format="YYYY-MM-DD"
        aria-label="选择任务时间范围（北京时间）"
        :shortcuts="shortcuts"
        unlink-panels
        @calendar-change="selecting = !$event?.[1]"
        @update:model-value="selecting = false"
      />
      <div class="studio-date-actions">
        <span>北京时间</span><ElButton text @click="change(null)">清空</ElButton
        ><ElButton @click="close">取消</ElButton
        ><ElButton type="primary" :disabled="!complete" @click="change(draft)">确定</ElButton>
      </div>
    </div>
  </ElPopover>
</template>
<style scoped>
.studio-date-range {
  justify-content: flex-start;
  min-width: 250px;
  color: var(--muted);
}
.studio-date-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 4px 0;
  border-top: 1px solid var(--line);
}
.studio-date-actions > span {
  margin-right: auto;
  color: var(--muted);
  font-size: 11px;
}
</style>
