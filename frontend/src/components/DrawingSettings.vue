<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { IconAdjustmentsHorizontal, IconCheck, IconCpu, IconHash, IconLayersSubtract, IconPhoto, IconSparkles, IconWand, IconX } from '@tabler/icons-vue'
import { available as optionsAvailable, countLimit as optionsCountLimit, normalizeOptions, ratio } from '../domain/generation'
import type { DrawingOptions, ImageBackground, ImageQuality, Model } from '../api'

const props = defineProps<{
  value: DrawingOptions
  models: Model[]
  remaining: number | null
  hasReference: boolean
}>()
const emit = defineEmits<{ close: []; apply: [options: DrawingOptions] }>()
const dialog = ref<HTMLDialogElement>()
const customInput = ref<HTMLInputElement>()
const draft = reactive<DrawingOptions>({ ...props.value })
const custom = ref(![1, 2, 3, 4, 5, 8, 10].includes(draft.count))
const customCount = ref(String(draft.count))
const error = ref('')
const selected = computed(() => props.models.find(model => String(model.id) === draft.model))
const presets = [1, 2, 3, 4, 5, 8, 10]
const qualities: { value: ImageQuality; label: string }[] = [
  { value: 'auto', label: '自动' }, { value: 'low', label: '低' }, { value: 'medium', label: '中' }, { value: 'high', label: '高' },
]
const backgrounds: { value: ImageBackground; label: string }[] = [
  { value: 'auto', label: '默认' }, { value: 'opaque', label: '不透明' }, { value: 'transparent', label: '透明' },
]
let opener: HTMLElement | null = null
let previousOverflow = ''

function available(field: keyof DrawingOptions, value: string | number) {
  return optionsAvailable(selected.value, { ...draft, [field]: value }, props.hasReference)
}
const countLimit = computed(() => optionsCountLimit(selected.value, draft, props.hasReference, props.remaining))
const valid = computed(() => !!selected.value && draft.count <= countLimit.value
  && optionsAvailable(selected.value, draft, props.hasReference))
const ratios = computed(() => [...new Set((selected.value?.sizes || []).map(ratio))].map(value => ({
  value, sizes: selected.value?.sizes.filter(size => ratio(size) === value) || [],
})))
const currentRatio = computed(() => ratio(draft.size))
const resolutions = computed(() => selected.value?.sizes.filter(size => ratio(size) === currentRatio.value) || [])
const limitHint = computed(() => props.remaining === null
  ? `当前参数每次最多生成 ${countLimit.value} 张`
  : `当前参数每次最多 ${countLimit.value} 张 · 今日剩余 ${props.remaining} 张`)
const summary = computed(() => `${selected.value?.name || '未选择模型'} · ${draft.size === 'auto' ? '自动比例' : currentRatio.value} · ${draft.count} 张`)

function normalizeModel() {
  Object.assign(draft, normalizeOptions(selected.value, draft, props.hasReference, props.remaining))
  customCount.value = String(draft.count)
  error.value = ''
}
watch(() => draft.model, normalizeModel)
watch(() => props.models, normalizeModel)
watch(() => props.remaining, () => {
  draft.count = Math.max(1, Math.min(draft.count, countLimit.value || 1))
  customCount.value = String(draft.count)
})
function chooseCount(value: number) {
  if (!available('count', value) || value > countLimit.value) return
  custom.value = false
  draft.count = value
  customCount.value = String(value)
  error.value = ''
}
async function chooseCustom() {
  custom.value = true
  await nextTick()
  customInput.value?.focus()
  customInput.value?.select()
}
function updateCount() {
  const value = Number(customCount.value)
  const integer = /^\d+$/.test(customCount.value) && Number.isInteger(value)
  draft.count = integer ? value : 0
  error.value = !integer || value < 1 || value > countLimit.value
    ? `请输入 1 到 ${countLimit.value} 之间的整数。` : ''
}
function chooseRatio(value: string) {
  if (value === currentRatio.value && available('size', draft.size)) return
  const size = ratios.value.find(item => item.value === value)?.sizes.find(size => available('size', size))
  if (size) draft.size = size
}
function ratioStyle(value: string) {
  const [width = 1, height = 1] = value.split(':').map(Number)
  const factor = 23 / Math.max(width, height)
  return { width: `${Math.max(8, width * factor)}px`, height: `${Math.max(8, height * factor)}px` }
}
function apply() {
  if (custom.value) updateCount()
  if (!valid.value) {
    error.value = props.remaining === 0 ? '今日额度已用完，请明天再试。' : '请检查生成数量和当前模型支持的参数组合。'
    return
  }
  emit('apply', { ...draft })
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  previousOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  normalizeModel()
  dialog.value?.showModal()
})
onUnmounted(() => {
  dialog.value?.close()
  document.body.style.overflow = previousOverflow
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <dialog ref="dialog" class="drawing-dialog" aria-labelledby="drawing-title" @cancel.prevent="emit('close')">
    <form class="drawing-layout" novalidate @submit.prevent="apply">
      <header class="drawing-header">
        <div><span class="drawing-symbol"><IconAdjustmentsHorizontal /></span><h2 id="drawing-title">画图设置</h2></div>
        <button class="icon-button" type="button" aria-label="关闭画图设置" @click="emit('close')"><IconX /></button>
      </header>
      <div class="drawing-body">
        <section class="drawing-group">
          <h3><IconCpu /> 生成模型</h3>
          <div v-if="models.length" class="drawing-models" role="group" aria-label="生成模型">
            <button v-for="model in models" :key="model.id" class="drawing-choice drawing-model" type="button"
              :aria-pressed="draft.model === String(model.id)" :disabled="hasReference && !model.supports_reference"
              :title="hasReference && !model.supports_reference ? '此模型不支持已上传的参考图' : model.name" @click="draft.model = String(model.id)">
              <IconPhoto /><span>{{ model.name }}<small>{{ model.supports_reference ? '文生图 / 参考图' : '文生图' }}</small></span><IconCheck v-if="draft.model === String(model.id)" class="model-check" />
            </button>
          </div>
          <p v-else class="drawing-note">暂无可用模型，请联系管理员配置渠道。</p>
        </section>
        <section class="drawing-group">
          <div class="drawing-group-heading"><h3><IconHash /> 生成数量</h3><span>{{ limitHint }}</span></div>
          <div class="drawing-counts" role="group" aria-label="生成数量">
            <button v-for="count in presets" :key="count" class="drawing-choice" type="button" :aria-pressed="!custom && draft.count === count"
              :disabled="count > countLimit || !available('count', count)" :title="count > countLimit ? limitHint : `${count} 张`" @click="chooseCount(count)">{{ count }}</button>
            <button class="drawing-choice" type="button" :aria-pressed="custom" :disabled="countLimit < 1" @click="chooseCustom">自定义</button>
          </div>
          <label v-if="custom" class="drawing-custom">生成张数
            <input ref="customInput" v-model="customCount" inputmode="numeric" maxlength="2" placeholder="输入张数" :aria-invalid="!!error" aria-describedby="drawing-count-hint" @input="updateCount">
            <span id="drawing-count-hint">1–{{ countLimit }} 张</span>
          </label>
        </section>
        <section class="drawing-group">
          <h3><IconPhoto /> 画面比例</h3>
          <div class="drawing-ratios" role="group" aria-label="画面比例">
            <button v-for="item in ratios" :key="item.value" class="drawing-choice" type="button" :aria-pressed="currentRatio === item.value"
              :disabled="!item.sizes.some(size => available('size', size))" @click="chooseRatio(item.value)">
              <IconWand v-if="item.value === 'auto'" /><span v-else class="ratio-shape" :style="ratioStyle(item.value)"></span>{{ item.value === 'auto' ? '自动' : item.value }}
            </button>
          </div>
          <div v-if="resolutions.length" class="drawing-resolution">
            <span>输出尺寸</span>
            <div role="group" aria-label="输出尺寸">
              <button v-for="size in resolutions" :key="size" type="button" :aria-pressed="draft.size === size" :disabled="!available('size', size)" @click="draft.size = size">{{ size === 'auto' ? '自动决定' : size.replace('x', ' × ') }}</button>
            </div>
          </div>
        </section>
        <div class="drawing-dual">
          <section class="drawing-group">
            <h3><IconLayersSubtract /> 背景</h3>
            <div class="drawing-backgrounds" role="group" aria-label="背景">
              <button v-for="item in backgrounds" :key="item.value" class="drawing-choice" type="button" :aria-pressed="draft.background === item.value"
                :disabled="!available('background', item.value)" @click="draft.background = item.value">{{ item.label }}</button>
            </div>
            <p class="drawing-note">{{ selected?.background_options?.length ? '默认由模型决定背景。' : '当前模型仅开放默认背景。' }}</p>
          </section>
          <section class="drawing-group">
            <h3><IconSparkles /> 图像质量</h3>
            <div class="drawing-qualities" role="group" aria-label="图像质量">
              <button v-for="item in qualities" :key="item.value" class="drawing-choice" type="button" :aria-pressed="draft.quality === item.value"
                :disabled="!available('quality', item.value)" @click="draft.quality = item.value">{{ item.label }}</button>
            </div>
            <p class="drawing-note">{{ selected?.quality_options?.length ? '更高质量可能需要更长生成时间。' : '当前模型仅开放自动质量。' }}</p>
          </section>
        </div>
        <p v-if="error" class="drawing-error" role="alert">{{ error }}</p>
        <p v-if="hasReference && selected && !selected.supports_reference" class="drawing-error" role="alert">当前模型不支持参考图，请切换模型或先移除参考图。</p>
        <p v-if="remaining === 0" class="drawing-error" role="status">今日额度已用完，请明天再试。</p>
      </div>
      <footer class="drawing-footer">
        <span>{{ summary }}</span><div><button class="button secondary" type="button" @click="emit('close')">取消</button><button class="button primary" type="submit" :disabled="!valid">完成</button></div>
      </footer>
    </form>
  </dialog>
</template>

<style scoped>
.drawing-dialog { width: min(780px, calc(100vw - 32px)); max-height: calc(100dvh - 40px); padding: 0; border: 1px solid var(--line); border-radius: 22px; background: #fff; color: var(--ink); box-shadow: 0 24px 90px rgb(24 24 27 / 16%); overflow: hidden; }
.drawing-dialog[open] { animation: settings-enter .24s cubic-bezier(.2,.8,.2,1) both; }
.drawing-dialog::backdrop { background: rgb(24 24 27 / 30%); backdrop-filter: blur(3px); }
.drawing-layout { display: grid; grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr) auto; min-width: 0; max-height: calc(100dvh - 42px); }
.drawing-header, .drawing-body, .drawing-footer { min-width: 0; }
.drawing-header { display: flex; align-items: center; justify-content: space-between; padding: 20px 24px; border-bottom: 1px solid var(--line); }
.drawing-header > div { display: flex; align-items: center; gap: 12px; }
.drawing-header h2 { margin: 0; font-size: 20px; letter-spacing: -.02em; }
.drawing-symbol { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 13px; background: var(--blue-tint); color: var(--blue); }
.drawing-symbol svg { width: 21px; height: 21px; }
.drawing-body { overflow-y: auto; overscroll-behavior: contain; padding: 24px; display: grid; gap: 26px; }
.drawing-group { min-width: 0; }
.drawing-group h3 { display: flex; align-items: center; gap: 8px; margin: 0 0 12px; font-size: 13px; font-weight: 650; }
.drawing-group h3 svg { width: 17px; height: 17px; color: var(--muted); }
.drawing-group-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
.drawing-group-heading > span { font-size: 11px; color: var(--muted); }
.drawing-choice { display: flex; align-items: center; justify-content: center; gap: 10px; min-width: 0; min-height: 44px; padding: 10px 13px; border: 1px solid var(--line); border-radius: 12px; background: #fff; color: var(--ink); font: inherit; font-size: 13px; cursor: pointer; transition: border-color .16s, background-color .16s, transform .16s; }
.drawing-choice:hover:not(:disabled) { background: var(--panel); border-color: #c6c6cf; transform: translateY(-1px); }
.drawing-choice[aria-pressed="true"], .drawing-choice[aria-pressed="true"]:hover:not(:disabled) { color: var(--blue); border-color: var(--blue); background: var(--blue-tint); font-weight: 650; }
.drawing-choice:focus-visible, .drawing-resolution button:focus-visible, .drawing-custom input:focus-visible { outline: 2px solid var(--blue); outline-offset: 3px; }
.drawing-choice:disabled { opacity: .42; background: var(--panel); cursor: not-allowed; }
.drawing-choice > svg { width: 18px; height: 18px; flex: none; }
.drawing-models { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.drawing-model { justify-content: flex-start; min-height: 62px; text-align: left; }
.drawing-model > span { min-width: 0; overflow-wrap: anywhere; }
.drawing-model small { display: block; margin-top: 3px; color: var(--muted); font-size: 11px; font-weight: 450; }
.drawing-model .model-check { margin-left: auto; width: 16px; height: 16px; }
.drawing-counts, .drawing-ratios { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.ratio-shape { display: inline-block; border: 1.6px solid currentColor; border-radius: 3px; flex: none; }
.drawing-resolution { display: flex; align-items: center; gap: 12px; margin-top: 12px; font-size: 11px; color: var(--muted); }
.drawing-resolution > span { white-space: nowrap; }
.drawing-resolution > div { display: flex; flex-wrap: wrap; gap: 6px; }
.drawing-resolution button { min-height: 30px; padding: 4px 10px; border: 1px solid transparent; border-radius: 999px; background: var(--panel); color: var(--muted); font: inherit; cursor: pointer; }
.drawing-resolution button[aria-pressed="true"] { background: var(--blue-tint); color: var(--blue); }
.drawing-resolution button:disabled { opacity: .4; cursor: not-allowed; }
.drawing-dual { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 20px; }
.drawing-backgrounds, .drawing-qualities { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
.drawing-qualities { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.drawing-note { margin: 9px 0 0; color: var(--muted); font-size: 11px; line-height: 1.6; }
.drawing-custom { display: flex; align-items: center; gap: 10px; margin-top: 10px; font-size: 12px; }
.drawing-custom input { width: 90px; min-height: 36px; padding: 6px 10px; border: 1px solid var(--line); border-radius: 9px; background: #fff; color: var(--ink); font: inherit; }
.drawing-custom > span { color: var(--muted); }
.drawing-error { margin: 0; padding: 10px 12px; border-radius: 10px; background: #fff1f0; color: #b42318; font-size: 12px; }
.drawing-footer { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 16px 24px; border-top: 1px solid var(--line); }
.drawing-footer > span { color: var(--muted); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.drawing-footer > div { display: flex; gap: 8px; flex: none; }
.drawing-footer .button { min-width: 74px; }
@keyframes settings-enter { from { opacity: 0; transform: translateY(10px) scale(.985); } to { opacity: 1; transform: translateY(0) scale(1); } }
@media (max-width: 560px) {
  .drawing-dialog { width: calc(100vw - 16px); max-height: calc(100dvh - 16px); border-radius: 18px; }
  .drawing-layout { max-height: calc(100dvh - 18px); }
  .drawing-header { padding: 14px 16px; }
  .drawing-header h2 { font-size: 18px; }
  .drawing-body { padding: 18px 16px; gap: 22px; }
  .drawing-dual { grid-template-columns: minmax(0, 1fr); gap: 22px; }
  .drawing-models { grid-template-columns: minmax(0, 1fr); }
  .drawing-group-heading { display: block; margin-bottom: 10px; }
  .drawing-group-heading h3 { margin-bottom: 3px; }
  .drawing-choice { padding: 9px 8px; gap: 7px; font-size: 12px; }
  .drawing-footer { padding: 12px 16px max(12px, env(safe-area-inset-bottom)); }
  .drawing-footer > span { max-width: 145px; }
}
@media (max-width: 360px) {
  .drawing-ratios { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (prefers-reduced-motion: reduce) { .drawing-dialog[open] { animation: none; } .drawing-choice { transition: none; } }
</style>
