<script setup lang="ts">
/**
 * 统一选择控件：支持禁用项、方向键、首尾定位、输入前缀检索与弹层定位。
 * 可用时使用浏览器 top layer 避免被父容器裁剪；关闭时移除所有临时全局监听。
 */
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'
import { IconCheck, IconChevronDown } from '@tabler/icons-vue'

type Value = string | number
type Option = { value: Value; label: string; disabled?: boolean }

defineOptions({ inheritAttrs: false })
const props = withDefaults(
  defineProps<{
    modelValue: Value
    options: Option[]
    label?: string
    id?: string
    placeholder?: string
    disabled?: boolean
  }>(),
  { placeholder: '请选择' },
)
const emit = defineEmits<{ 'update:modelValue': [value: Value] }>()
const uid = useId()
const listId = `studio-options-${uid}`
const trigger = ref<HTMLButtonElement>()
const popup = ref<HTMLElement>()
const open = ref(false)
const active = ref(-1)
const geometry = ref<Record<string, string>>({})
const portalTarget = shallowRef<HTMLElement>()
const useTopLayer = typeof HTMLElement !== 'undefined' && 'showPopover' in HTMLElement.prototype
const selected = computed(() =>
  props.options.findIndex((option) => option.value === props.modelValue),
)
const unavailable = computed(
  () => props.disabled || !props.options.some((option) => !option.disabled),
)
let search = ''
let lastKeyTime = 0
let positionFrame = 0

function edgeOption(fromEnd = false) {
  if (!fromEnd) return props.options.findIndex((option) => !option.disabled)
  const offset = [...props.options].reverse().findIndex((option) => !option.disabled)
  return offset === -1 ? -1 : props.options.length - 1 - offset
}

/** 根据可用视口空间决定向上或向下展开，避免长菜单超出窗口。 */
function positionMenu() {
  if (!trigger.value) return
  const bounds = trigger.value.getBoundingClientRect()
  const view = window.visualViewport
  const left = view?.offsetLeft ?? 0
  const top = view?.offsetTop ?? 0
  const width = view?.width ?? document.documentElement.clientWidth
  const height = view?.height ?? document.documentElement.clientHeight
  if (bounds.bottom <= top || bounds.top >= top + height || bounds.width === 0) {
    close()
    return
  }
  const below = top + height - bounds.bottom - 14
  const above = bounds.top - top - 14
  const preferredHeight = Math.min(280, props.options.length * 38 + 12)
  const opensAbove = below < preferredHeight && above > below
  const menuWidth = Math.min(Math.max(0, width - 16), Math.max(bounds.width, 148))
  geometry.value = {
    left: `${Math.max(left + 8, Math.min(bounds.left, left + width - menuWidth - 8))}px`,
    width: `${menuWidth}px`,
    maxHeight: `${Math.max(0, Math.min(280, opensAbove ? above : below))}px`,
    ...(opensAbove
      ? { bottom: `${document.documentElement.clientHeight - bounds.top + 6}px` }
      : { top: `${bounds.bottom + 6}px` }),
  }
}

function queuePosition(event?: Event) {
  if (event && event.target instanceof Node && popup.value?.contains(event.target)) return
  if (positionFrame) return
  positionFrame = window.requestAnimationFrame(() => {
    positionFrame = 0
    positionMenu()
  })
}

function revealActive() {
  const menu = popup.value
  const option = document.getElementById(`${listId}-${active.value}`)
  if (!menu || !option) return
  const menuBounds = menu.getBoundingClientRect()
  const optionBounds = option.getBoundingClientRect()
  if (optionBounds.bottom > menuBounds.bottom)
    menu.scrollTop += optionBounds.bottom - menuBounds.bottom + 4
  if (optionBounds.top < menuBounds.top) menu.scrollTop -= menuBounds.top - optionBounds.top + 4
}

function outside(event: Event) {
  const target = event.target as Node
  if (!trigger.value?.contains(target) && !popup.value?.contains(target)) close()
}

function close() {
  open.value = false
  if (useTopLayer && popup.value?.matches(':popover-open')) popup.value.hidePopover()
  search = ''
  window.removeEventListener('pointerdown', outside, true)
  window.removeEventListener('focusin', outside, true)
  window.removeEventListener('resize', queuePosition)
  window.removeEventListener('scroll', queuePosition, true)
  window.visualViewport?.removeEventListener('resize', queuePosition)
  window.visualViewport?.removeEventListener('scroll', queuePosition)
  if (positionFrame) window.cancelAnimationFrame(positionFrame)
  positionFrame = 0
}

/** 先确定可用的活动项，再等待DOM挂载后打开顶层弹层并绑定监听。 */
async function show(fromEnd = false) {
  if (unavailable.value || open.value || !trigger.value) return
  active.value =
    selected.value >= 0 && !props.options[selected.value]?.disabled
      ? selected.value
      : edgeOption(fromEnd)
  portalTarget.value = trigger.value.closest<HTMLDialogElement>('dialog[open]') ?? document.body
  open.value = true
  positionMenu()
  await nextTick()
  if (!open.value || !popup.value) return
  if (useTopLayer) popup.value.showPopover()
  revealActive()
  window.addEventListener('pointerdown', outside, true)
  window.addEventListener('focusin', outside, true)
  window.addEventListener('resize', queuePosition)
  window.addEventListener('scroll', queuePosition, true)
  window.visualViewport?.addEventListener('resize', queuePosition)
  window.visualViewport?.addEventListener('scroll', queuePosition)
}

/** 循环遍历时跳过禁用项，键盘焦点不能落在不可选择的能力组合上。 */
function move(step: number) {
  const size = props.options.length
  for (let offset = 1; offset <= size; offset++) {
    const index = (active.value + step * offset + size) % size
    if (props.options[index]?.disabled) continue
    active.value = index
    revealActive()
    break
  }
}

function choose(index: number) {
  const option = props.options[index]
  if (!option || option.disabled) return
  close()
  trigger.value?.focus({ preventScroll: true })
  emit('update:modelValue', option.value)
}

/** 处理原生选择器惯用键位；Escape 只关闭本控件，避免连带关闭外层对话框。 */
async function keydown(event: KeyboardEvent) {
  if (event.key === 'Tab') {
    if (open.value) close()
    return
  }
  if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    event.stopPropagation()
    close()
    return
  }
  if (event.altKey && event.key === 'ArrowUp' && open.value) {
    event.preventDefault()
    close()
    return
  }
  if (['ArrowDown', 'ArrowUp', 'Home', 'End', 'Enter', ' '].includes(event.key)) {
    event.preventDefault()
    if (!open.value) {
      await show(event.key === 'ArrowUp' || event.key === 'End')
      if (event.key !== 'Home' && event.key !== 'End') return
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      move(event.key === 'ArrowDown' ? 1 : -1)
    } else if (event.key === 'Home' || event.key === 'End') {
      active.value = edgeOption(event.key === 'End')
      revealActive()
    } else {
      choose(active.value)
    }
    return
  }
  if (event.key.length !== 1 || event.ctrlKey || event.metaKey || event.altKey || event.isComposing)
    return
  event.preventDefault()
  if (!open.value) await show()
  const time = Date.now()
  const letter = event.key.toLocaleLowerCase()
  search = time - lastKeyTime > 650 || search === letter ? letter : search + letter
  lastKeyTime = time
  const start = search.length === 1 ? active.value + 1 : 0
  const size = props.options.length
  for (let offset = 0; offset < size; offset++) {
    const index = (start + offset) % size
    const option = props.options[index]
    if (!option.disabled && option.label.toLocaleLowerCase().startsWith(search)) {
      active.value = index
      revealActive()
      break
    }
  }
}

watch(unavailable, (disabled) => {
  if (disabled && open.value) close()
})
watch(
  () => props.options,
  async () => {
    if (!open.value) return
    if (!props.options[active.value] || props.options[active.value]?.disabled) {
      active.value = edgeOption()
    }
    queuePosition()
    await nextTick()
    revealActive()
  },
)
onBeforeUnmount(() => {
  if (open.value) close()
})
</script>

<template>
  <div class="studio-select">
    <button
      :id="id"
      ref="trigger"
      v-bind="$attrs"
      class="studio-select-trigger"
      type="button"
      role="combobox"
      :disabled="unavailable"
      :aria-label="label"
      aria-haspopup="listbox"
      :aria-expanded="open"
      :aria-controls="open ? listId : undefined"
      :aria-activedescendant="open && options[active] ? `${listId}-${active}` : undefined"
      @click="open ? close() : show()"
      @keydown="keydown"
    >
      <span :class="{ 'studio-select-placeholder': selected < 0 }">{{
        options[selected]?.label ?? placeholder
      }}</span>
      <IconChevronDown aria-hidden="true" />
    </button>
    <Teleport v-if="open && portalTarget" :to="portalTarget" :disabled="useTopLayer">
      <ul
        :id="listId"
        ref="popup"
        class="studio-select-popup"
        role="listbox"
        :aria-label="label || '可选值'"
        :popover="useTopLayer ? 'manual' : undefined"
        :style="geometry"
      >
        <li
          v-for="(option, index) in options"
          :id="`${listId}-${index}`"
          :key="option.value"
          class="studio-select-option"
          role="option"
          :aria-selected="selected === index"
          :aria-disabled="option.disabled || undefined"
          :data-active="active === index"
          @pointermove="!option.disabled && (active = index)"
          @mousedown.prevent
          @click="choose(index)"
        >
          <span>{{ option.label }}</span>
          <IconCheck v-if="selected === index" aria-hidden="true" />
        </li>
      </ul>
    </Teleport>
  </div>
</template>

<style scoped>
.studio-select {
  position: relative;
  min-width: 0;
}
.studio-select-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  min-height: 40px;
  padding: 8px 11px;
  border: 1px solid var(--line);
  border-radius: var(--control-radius);
  color: var(--ink);
  background: var(--white);
  font: inherit;
  font-size: 14px;
  font-weight: 500;
  text-align: start;
  transition:
    color var(--motion-fast),
    background-color var(--motion-fast);
}
.studio-select-trigger:hover:not(:disabled) {
  background: var(--panel);
}
.studio-select-trigger[aria-expanded='true'] {
  color: var(--accent);
}
.studio-select .studio-select-trigger:focus {
  outline: none;
  box-shadow: none;
}
.studio-select-trigger:focus-visible > span {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.studio-select-trigger > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.studio-select-placeholder {
  color: var(--muted);
}
.studio-select-trigger > svg {
  width: 16px;
  height: 16px;
  flex: none;
  color: var(--muted);
  transition: transform 0.16s;
}
.studio-select-trigger[aria-expanded='true'] > svg {
  color: var(--accent);
  transform: rotate(180deg);
}
.studio-select-popup {
  position: fixed;
  z-index: 100;
  inset: auto;
  margin: 0;
  padding: 5px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--line);
  border-radius: var(--control-radius);
  background: var(--white);
  color: var(--ink);
  box-shadow: var(--floating-shadow);
  list-style: none;
  animation: studio-select-enter 0.15s ease-out both;
  scrollbar-width: thin;
}
.studio-select-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-height: 38px;
  padding: 6px 9px;
  border-radius: 8px;
  color: inherit;
  font-size: 14px;
  line-height: 1.4;
  overflow-wrap: anywhere;
  cursor: pointer;
}
.studio-select-option[data-active='true'] {
  background: var(--accent-tint);
}
.studio-select-option[aria-selected='true'] {
  color: var(--accent);
  font-weight: 600;
}
.studio-select-option[aria-disabled='true'] {
  color: var(--muted);
  opacity: 0.65;
  cursor: default;
}
.studio-select-option svg {
  width: 15px;
  height: 15px;
  flex: none;
}
@keyframes studio-select-enter {
  from {
    opacity: 0;
    translate: 0 -3px;
  }
  to {
    opacity: 1;
    translate: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .studio-select-trigger,
  .studio-select-trigger > svg {
    transition: none;
  }
  .studio-select-popup {
    animation: none;
  }
}
</style>
