<script setup lang="ts">
/** 日期范围选择：独立草稿、双月日历、快捷范围和键盘导航；确认后才更新筛选值。 */
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import {
  IconCalendar,
  IconChevronLeft,
  IconChevronRight,
  IconChevronsLeft,
  IconChevronsRight,
  IconX,
} from '@tabler/icons-vue'
import {
  addDays,
  beijingToday,
  calendarWeeks,
  orderedRange,
  rangePreset,
  shiftMonth,
  validDate,
} from '../shared/dateRange.ts'

const props = withDefaults(defineProps<{ start: string; end: string; disabled?: boolean }>(), {
  disabled: false,
})
const emit = defineEmits<{ 'update:start': [value: string]; 'update:end': [value: string] }>()
const identifier = `date-range-${useId()}`
const trigger = ref<HTMLButtonElement>()
const popup = ref<HTMLElement>()
const open = ref(false)
const today = ref(beijingToday())
const draftStart = ref(''),
  draftEnd = ref(''),
  hovered = ref('')
const month = ref(today.value.slice(0, 7))
const focusDate = ref(today.value)
const position = ref({ left: '12px', top: '12px', width: '620px' })
const months = computed(() => [month.value, shiftMonth(month.value, 1)])
const canConfirm = computed(() => validDate(draftStart.value) && validDate(draftEnd.value))
const label = computed(() =>
  props.start || props.end ? `${props.start || '不限'} 至 ${props.end || '不限'}` : '选择时间范围',
)
const preview = computed(() =>
  draftStart.value
    ? orderedRange(draftStart.value, draftEnd.value || hovered.value || draftStart.value)
    : ['', ''],
)
const topLayer = typeof HTMLElement !== 'undefined' && 'showPopover' in HTMLElement.prototype

function monthTitle(value: string) {
  return `${Number(value.slice(0, 4))} 年 ${Number(value.slice(5))} 月`
}
function place() {
  if (!trigger.value || !popup.value) return
  const anchor = trigger.value.getBoundingClientRect()
  const width = Math.min(620, document.documentElement.clientWidth - 24)
  const height = popup.value.getBoundingClientRect().height
  const viewport = document.documentElement.clientHeight
  const below = anchor.bottom + 8
  position.value = {
    left: `${Math.max(12, Math.min(anchor.left, document.documentElement.clientWidth - width - 12))}px`,
    top: `${Math.max(12, below + height <= viewport - 12 ? below : Math.min(anchor.top - height - 8, viewport - height - 12))}px`,
    width: `${width}px`,
  }
}
function close(returnFocus = true) {
  open.value = false
  popup.value?.hidePopover?.()
  window.removeEventListener('pointerdown', outside, true)
  window.removeEventListener('focusin', outside, true)
  window.removeEventListener('resize', place)
  window.removeEventListener('scroll', place, true)
  if (returnFocus) trigger.value?.focus()
}
function outside(event: Event) {
  const node = event.target as Node
  if (!trigger.value?.contains(node) && !popup.value?.contains(node)) close(false)
}
async function show() {
  if (props.disabled) return
  if (open.value) {
    close()
    return
  }
  draftStart.value = validDate(props.start) ? props.start : ''
  draftEnd.value = validDate(props.end) ? props.end : ''
  hovered.value = ''
  today.value = beijingToday()
  focusDate.value = draftStart.value || today.value
  month.value = focusDate.value.slice(0, 7)
  open.value = true
  await nextTick()
  if (!open.value) return
  if (topLayer) popup.value?.showPopover()
  place()
  await focusDay()
  window.addEventListener('pointerdown', outside, true)
  window.addEventListener('focusin', outside, true)
  window.addEventListener('resize', place)
  window.addEventListener('scroll', place, true)
}
async function focusDay() {
  await nextTick()
  popup.value?.querySelector<HTMLButtonElement>(`[data-date="${focusDate.value}"]`)?.focus()
}
function selectDay(value: string) {
  focusDate.value = value
  if (!draftStart.value || draftEnd.value) {
    draftStart.value = value
    draftEnd.value = ''
  } else [draftStart.value, draftEnd.value] = orderedRange(draftStart.value, value)
  hovered.value = ''
}
function navigate(offset: number) {
  const target = shiftMonth(month.value, offset)
  // 约束四位年份，避免跨过日期协议支持的表示范围。
  if (!/^\d{4}-\d{2}$/.test(target) || target < '0001-01' || target > '9999-11') return
  month.value = target
  focusDate.value = `${target}-01`
}
async function dayKey(event: KeyboardEvent, value: string) {
  let offset = (
    { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 } as Record<string, number>
  )[event.key]
  if (event.key === 'Home' || event.key === 'End') {
    const weekday = (new Date(`${value}T00:00:00Z`).getUTCDay() + 6) % 7
    offset = event.key === 'Home' ? -weekday : 6 - weekday
  }
  if (event.key === 'PageUp' || event.key === 'PageDown') {
    event.preventDefault()
    navigate((event.key === 'PageUp' ? -1 : 1) * (event.shiftKey ? 12 : 1))
    await focusDay()
    return
  }
  if (offset === undefined) return
  event.preventDefault()
  const target = addDays(value, offset)
  if (!validDate(target) || target < '0001-01-01' || target > '9999-11-30') return
  focusDate.value = target
  if (!months.value.includes(target.slice(0, 7))) month.value = target.slice(0, 7)
  await focusDay()
}
function preset(value: Parameters<typeof rangePreset>[0]) {
  ;[draftStart.value, draftEnd.value] = rangePreset(value)
  month.value = draftStart.value.slice(0, 7)
  focusDate.value = draftStart.value
  hovered.value = ''
}
function confirm() {
  if (!canConfirm.value) return
  emit('update:start', draftStart.value)
  emit('update:end', draftEnd.value)
  close()
}
function clear() {
  emit('update:start', '')
  emit('update:end', '')
  close()
}
watch(
  () => props.disabled,
  (value) => {
    if (value && open.value) close(false)
  },
)
onBeforeUnmount(() => close(false))
</script>
<template>
  <button
    ref="trigger"
    class="date-range-trigger"
    data-field-control
    type="button"
    aria-label="选择任务时间范围（北京时间）"
    aria-haspopup="dialog"
    :aria-expanded="open"
    :aria-controls="identifier"
    :disabled="disabled"
    @click="show"
  >
    <IconCalendar /><span :class="{ placeholder: !start && !end }">{{ label }}</span>
  </button>
  <Teleport to="body">
    <section
      v-show="open"
      :id="identifier"
      ref="popup"
      class="date-range-popup"
      :popover="topLayer ? 'manual' : undefined"
      role="dialog"
      :aria-labelledby="`${identifier}-title`"
      :style="position"
      @keydown.esc.stop.prevent="close()"
    >
      <header>
        <strong :id="`${identifier}-title`">选择时间范围</strong
        ><button class="date-icon" type="button" aria-label="关闭日期选择" @click="close()">
          <IconX />
        </button>
      </header>
      <div class="date-shortcuts" role="group" aria-label="快捷日期范围">
        <button type="button" @click="preset('today')">今天</button
        ><button type="button" @click="preset('week')">最近 7 天</button
        ><button type="button" @click="preset('month')">最近 30 天</button
        ><button type="button" @click="preset('currentMonth')">本月</button><span>北京时间</span>
      </div>
      <div class="date-calendars">
        <div v-for="(value, index) in months" :key="value" class="date-calendar">
          <div class="date-month-heading">
            <div>
              <button
                v-if="index === 0"
                class="date-icon"
                type="button"
                aria-label="上一年"
                @click="navigate(-12)"
              >
                <IconChevronsLeft /></button
              ><button
                v-if="index === 0"
                class="date-icon"
                type="button"
                aria-label="上个月"
                @click="navigate(-1)"
              >
                <IconChevronLeft />
              </button>
            </div>
            <strong>{{ monthTitle(value) }}</strong>
            <div>
              <button
                v-if="index === 1"
                class="date-icon"
                type="button"
                aria-label="下个月"
                @click="navigate(1)"
              >
                <IconChevronRight /></button
              ><button
                v-if="index === 1"
                class="date-icon"
                type="button"
                aria-label="下一年"
                @click="navigate(12)"
              >
                <IconChevronsRight />
              </button>
            </div>
          </div>
          <table role="grid" :aria-label="monthTitle(value)">
            <thead>
              <tr>
                <th
                  v-for="day in ['一', '二', '三', '四', '五', '六', '日']"
                  :key="day"
                  scope="col"
                >
                  {{ day }}
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(week, row) in calendarWeeks(value)" :key="row">
                <td
                  v-for="(day, column) in week"
                  :key="column"
                  role="gridcell"
                  :aria-selected="
                    day
                      ? !!draftStart && day.value >= preview[0] && day.value <= preview[1]
                      : undefined
                  "
                  :class="{
                    'date-in-range':
                      day && draftStart && day.value >= preview[0] && day.value <= preview[1],
                  }"
                >
                  <button
                    v-if="day"
                    type="button"
                    :data-date="day.value"
                    :tabindex="focusDate === day.value ? 0 : -1"
                    :aria-label="day.value"
                    :aria-current="day.value === today ? 'date' : undefined"
                    :class="{
                      'date-selected': day.value === draftStart || day.value === draftEnd,
                      'date-today': day.value === today,
                    }"
                    @click="selectDay(day.value)"
                    @mouseenter="hovered = day.value"
                    @focus="focusDate = day.value"
                    @keydown="dayKey($event, day.value)"
                  >
                    {{ day.day }}
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <footer>
        <span aria-live="polite">{{
          draftStart ? `${draftStart} 至 ${draftEnd || '选择结束日期'}` : '选择开始日期'
        }}</span>
        <div>
          <button class="date-clear" type="button" @click="clear">清空</button
          ><button class="date-cancel" type="button" @click="close()">取消</button
          ><button class="date-confirm" type="button" :disabled="!canConfirm" @click="confirm">
            确定
          </button>
        </div>
      </footer>
    </section>
  </Teleport>
</template>
<style scoped>
.date-range-trigger {
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 40px;
  padding: 8px 12px;
  min-width: 260px;
  width: auto;
  border: 1px solid var(--line);
  border-radius: var(--button-radius);
  background: var(--white);
  color: var(--ink);
  font-size: 13px;
  text-align: left;
}
.date-range-trigger:hover:not(:disabled) {
  background: var(--panel);
}
.date-range-trigger[aria-expanded='true'] {
  color: var(--accent);
}
.date-range-trigger:focus {
  outline: none;
}
.date-range-trigger:focus-visible > span {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.date-range-trigger > svg,
.placeholder {
  color: var(--muted);
}
.date-range-popup {
  position: fixed;
  inset: auto;
  margin: 0;
  padding: 0;
  max-width: calc(100vw - 24px);
  max-height: calc(100dvh - 24px);
  overflow: auto;
  z-index: 150;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  color: var(--ink);
  background: var(--white);
  box-shadow: var(--floating-shadow);
  font-size: 13px;
}
.date-range-popup header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  border-bottom: 1px solid var(--line);
}
.date-range-popup header strong {
  font-size: 14px;
}
.date-shortcuts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  padding: 12px 16px;
}
.date-shortcuts button,
.date-clear,
.date-cancel,
.date-confirm {
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: var(--button-small-radius);
  background: var(--white);
  font: inherit;
}
.date-shortcuts button:hover,
.date-clear:hover,
.date-cancel:hover {
  color: var(--accent);
  border-color: var(--accent);
  background: var(--accent-tint);
}
.date-shortcuts > span {
  margin-left: auto;
  font-size: 12px;
  color: var(--muted);
}
.date-calendars {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  padding: 0 12px 12px;
}
.date-calendar {
  min-width: 0;
  padding: 0 6px;
}
.date-calendar + .date-calendar {
  border-left: 1px solid var(--line);
}
.date-month-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  min-height: 42px;
}
.date-month-heading > div {
  display: flex;
  width: 56px;
}
.date-month-heading strong {
  font-size: 13px;
}
.date-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 28px;
  height: 28px;
  padding: 4px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--muted);
}
.date-icon:hover {
  color: var(--accent);
  background: var(--accent-tint);
}
.date-icon svg {
  width: 16px;
  height: 16px;
}
.date-calendar table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  text-align: center;
}
.date-calendar th {
  height: 32px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 400;
}
.date-calendar td {
  padding: 2px 0;
  height: 36px;
}
.date-calendar td.date-in-range {
  background: var(--accent-tint);
}
.date-calendar td button {
  display: block;
  width: 32px;
  height: 32px;
  margin: auto;
  padding: 0;
  border: 0;
  border-radius: 8px;
  background: transparent;
  font: inherit;
}
.date-calendar td button:hover {
  background: var(--accent-tint);
  color: var(--accent);
}
.date-calendar td .date-today {
  color: var(--accent);
  font-weight: 700;
}
.date-calendar td .date-selected {
  color: var(--white);
  background: var(--accent);
}
.date-calendar td .date-selected:hover {
  color: var(--white);
  background: var(--primary-hover);
}
.date-range-popup footer {
  position: sticky;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  border-top: 1px solid var(--line);
  background: var(--white);
}
.date-range-popup footer > span {
  font-size: 12px;
  color: var(--muted);
}
.date-range-popup footer > div {
  display: flex;
  gap: 7px;
}
.date-range-popup .date-confirm {
  color: var(--white);
  background: var(--primary);
  border-color: var(--primary);
}
.date-range-popup .date-confirm:hover:not(:disabled) {
  background: var(--primary-hover);
  border-color: var(--primary-hover);
}
@media (max-width: 540px) {
  .date-range-trigger {
    min-width: 0;
    width: 100%;
  }
  .date-calendars {
    grid-template-columns: 1fr;
  }
  .date-calendar + .date-calendar {
    border-left: 0;
    margin-top: 8px;
  }
  .date-range-popup footer {
    flex-wrap: wrap;
  }
  .date-range-popup footer > div {
    margin-left: auto;
  }
}
</style>
