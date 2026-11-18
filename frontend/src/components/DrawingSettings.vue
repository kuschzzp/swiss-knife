<script setup lang="ts">
/**
 * 画图设置弹窗：在局部副本编辑参数，只有确认后才发送给父组件。
 * 所有可选项共用领域能力判断，确保尺寸、张数、质量与背景来自同一可用渠道组合。
 */
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import {
  IconAdjustmentsHorizontal,
  IconCheck,
  IconCpu,
  IconLayersSubtract,
  IconPhoto,
  IconSparkles,
  IconWand,
  IconX,
} from '@tabler/icons-vue'
import {
  available as optionsAvailable,
  countLimit as optionsCountLimit,
  normalizeOptions,
  referenceLimit,
  ratio,
  selectOption,
  type SettingField,
} from '../domain/generation'
import type { DrawingOptions, ImageBackground, ImageQuality, Model } from '../api'
import { imageRatioChoices } from '../domain/imageSizes'

const props = defineProps<{
  value: DrawingOptions
  models: Model[]
  remaining: number | null
  hasReference?: boolean
  referenceCount?: number
}>()
const emit = defineEmits<{ close: []; apply: [options: DrawingOptions] }>()
const dialog = ref<HTMLDialogElement>()
const customInput = ref<HTMLInputElement>()
// 父级草稿还含文件、只读首图getter等状态，弹窗只复制参数，避免保存时回写这些字段。
const { model, size, count, quality, background } = props.value
const draft = reactive<DrawingOptions>({ model, size, count, quality, background })
const custom = ref(![1, 2, 3, 4, 5, 8, 10].includes(draft.count))
const customCount = ref(String(draft.count))
const error = ref('')
const adjustment = ref('')
const selected = computed(() => props.models.find((model) => String(model.id) === draft.model))
const references = computed(() => props.referenceCount ?? Number(!!props.hasReference))
const presets = [1, 2, 3, 4, 5, 8, 10]
const qualities: { value: ImageQuality; label: string }[] = [
  { value: 'auto', label: '自动' },
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
]
const backgrounds: { value: ImageBackground; label: string }[] = [
  { value: 'auto', label: '默认' },
  { value: 'opaque', label: '不透明' },
  { value: 'transparent', label: '透明' },
]
let opener: HTMLElement | null = null
let previousOverflow = ''

function candidate<K extends SettingField>(field: K, value: DrawingOptions[K]) {
  return selectOption(selected.value, draft, references.value, field, value, props.remaining)
}
function available<K extends SettingField>(field: K, value: DrawingOptions[K]) {
  return candidate(field, value) !== null
}
const countLimit = computed(() =>
  optionsCountLimit(selected.value, draft, references.value, props.remaining),
)
/** 数量按钮允许切换到其他兼容渠道，不能被当前参数组合的上限锁死。 */
const selectableCountLimit = computed(() =>
  Math.max(
    0,
    ...Array.from({ length: 10 }, (_, index) => index + 1).filter((n) => available('count', n)),
  ),
)
const valid = computed(
  () =>
    !!selected.value &&
    draft.count <= countLimit.value &&
    optionsAvailable(selected.value, draft, references.value),
)
const ratios = computed(() => imageRatioChoices(selected.value?.sizes || []))
const currentRatio = computed(() => ratio(draft.size))
const limitHint = computed(() =>
  props.remaining === null
    ? `此模型每次最多生成 ${selectableCountLimit.value} 张`
    : `此模型每次最多 ${selectableCountLimit.value} 张 · 今日剩余 ${props.remaining} 张`,
)
const summary = computed(
  () =>
    `${selected.value?.name || '未选择模型'} · ${draft.size === 'auto' ? '自动比例' : currentRatio.value} · ${draft.count} 张`,
)

/** 模型或目录变动时归一化局部设置，不直接修改父级草稿。 */
function normalizeModel() {
  Object.assign(draft, normalizeOptions(selected.value, draft, references.value, props.remaining))
  customCount.value = String(draft.count)
  custom.value = !presets.includes(draft.count)
  error.value = ''
  adjustment.value = ''
}
watch(() => draft.model, normalizeModel)
watch(() => props.models, normalizeModel, { deep: true })
watch(references, normalizeModel)
watch(() => props.remaining, normalizeModel)

/** 原子应用完整候选，并告知哪些关联字段发生调整；父级草稿仍只在点击完成时更新。 */
function choose<K extends SettingField>(field: K, value: DrawingOptions[K]) {
  const next = candidate(field, value)
  if (!next) return false
  const labels: Record<SettingField, string> = {
    size: '输出尺寸',
    count: '生成数量',
    quality: '图像质量',
    background: '背景',
  }
  const changed = (Object.keys(labels) as SettingField[])
    .filter((key) => key !== field && next[key] !== draft[key])
    .map((key) => labels[key])
  adjustment.value = changed.length ? `已同步调整${changed.join('、')}，以匹配可用渠道。` : ''
  Object.assign(draft, next)
  customCount.value = String(draft.count)
  error.value = ''
  return true
}
function chooseCount(value: number) {
  if (!choose('count', value)) return
  custom.value = false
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
  if (integer && choose('count', value)) return
  draft.count = integer ? value : 0
  error.value = `请输入 1 到 ${selectableCountLimit.value} 之间的整数。`
}
/** 同一比例可能有多个分辨率，只选择与其余参数同时兼容的尺寸。 */
function chooseRatio(value: string) {
  if (value === currentRatio.value && available('size', draft.size)) return
  const size = ratios.value
    .find((item) => item.value === value)
    ?.sizes.find((size) => available('size', size))
  if (size) choose('size', size)
}
function ratioHint(item: { value: string; sizes: readonly string[] }) {
  if (!item.sizes.length) return '当前模型尚未开放此比例，可联系管理员核对渠道支持后配置。'
  if (!item.sizes.some((size) => available('size', size))) {
    return '没有支持当前参考图的可用渠道开放此比例。'
  }
  return `${item.value === 'auto' ? '自动比例' : item.value} · ${item.sizes.join(' / ')}`
}
function ratioStyle(value: string) {
  const [width = 1, height = 1] = value.split(':').map(Number)
  const factor = 23 / Math.max(width, height)
  return { width: `${Math.max(8, width * factor)}px`, height: `${Math.max(8, height * factor)}px` }
}
/** 最后再次校验组合与额度，只有合法副本才能通过 apply 事件提交。 */
function apply() {
  if (custom.value) updateCount()
  if (!valid.value) {
    error.value =
      props.remaining === 0
        ? '今日额度已用完，请明天再试。'
        : '请检查生成数量和当前模型支持的参数组合。'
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
  <dialog
    ref="dialog"
    class="drawing-dialog"
    aria-labelledby="drawing-title"
    @cancel.prevent="emit('close')"
  >
    <form class="drawing-layout" novalidate @submit.prevent="apply">
      <header class="drawing-header">
        <div>
          <span class="drawing-symbol"><IconAdjustmentsHorizontal /></span>
          <h2 id="drawing-title">画图设置</h2>
        </div>
        <button class="icon-button" type="button" aria-label="关闭画图设置" @click="emit('close')">
          <IconX />
        </button>
      </header>
      <div class="drawing-body">
        <section class="drawing-group">
          <h3><IconCpu /> 生成模型</h3>
          <div v-if="models.length" class="drawing-models" role="group" aria-label="生成模型">
            <button
              v-for="model in models"
              :key="model.id"
              class="drawing-choice drawing-model"
              type="button"
              :aria-pressed="draft.model === String(model.id)"
              :disabled="references > referenceLimit(model)"
              :title="
                references > referenceLimit(model) ? '此模型不支持当前参考图数量' : model.name
              "
              @click="draft.model = String(model.id)"
            >
              <IconPhoto /><span
                >{{ model.name
                }}<small>{{ model.supports_reference ? '文生图 / 参考图' : '文生图' }}</small></span
              ><IconCheck v-if="draft.model === String(model.id)" class="model-check" />
            </button>
          </div>
          <p v-else class="drawing-note">暂无可用模型，请联系管理员配置渠道。</p>
        </section>
        <section class="drawing-group">
          <h3>生成数量</h3>
          <div class="drawing-counts" role="group" aria-label="生成数量">
            <button
              v-for="count in presets"
              :key="count"
              class="drawing-choice"
              type="button"
              :aria-pressed="!custom && draft.count === count"
              :disabled="!available('count', count)"
              :title="!available('count', count) ? limitHint : `${count} 张`"
              @click="chooseCount(count)"
            >
              {{ count }}
            </button>
            <button
              class="drawing-choice"
              type="button"
              :aria-pressed="custom"
              :disabled="selectableCountLimit < 1"
              @click="chooseCustom"
            >
              自定义
            </button>
          </div>
          <label v-if="custom" class="drawing-custom"
            >生成张数
            <input
              ref="customInput"
              v-model="customCount"
              inputmode="numeric"
              maxlength="2"
              placeholder="输入张数"
              :aria-invalid="!!error"
              aria-describedby="drawing-count-hint"
              @input="updateCount"
            />
            <span id="drawing-count-hint">1–{{ selectableCountLimit }} 张</span>
          </label>
        </section>
        <section class="drawing-group">
          <h3><IconPhoto /> 画面比例</h3>
          <div class="drawing-ratios" role="group" aria-label="画面比例">
            <button
              v-for="item in ratios"
              :key="item.value"
              class="drawing-choice"
              type="button"
              :aria-pressed="currentRatio === item.value"
              :disabled="!item.sizes.some((size) => available('size', size))"
              :title="ratioHint(item)"
              @click="chooseRatio(item.value)"
            >
              <IconWand v-if="item.value === 'auto'" /><span
                v-else
                class="ratio-shape"
                :style="ratioStyle(item.value)"
              ></span
              >{{ item.value === 'auto' ? '自动' : item.value }}
            </button>
          </div>
        </section>
        <div class="drawing-dual">
          <section class="drawing-group">
            <h3><IconLayersSubtract /> 背景</h3>
            <div class="drawing-backgrounds" role="group" aria-label="背景">
              <button
                v-for="item in backgrounds"
                :key="item.value"
                class="drawing-choice"
                type="button"
                :aria-pressed="draft.background === item.value"
                :disabled="!available('background', item.value)"
                @click="choose('background', item.value)"
              >
                {{ item.label }}
              </button>
            </div>
          </section>
          <section class="drawing-group">
            <h3><IconSparkles /> 图像质量</h3>
            <div class="drawing-qualities" role="group" aria-label="图像质量">
              <button
                v-for="item in qualities"
                :key="item.value"
                class="drawing-choice"
                type="button"
                :aria-pressed="draft.quality === item.value"
                :disabled="!available('quality', item.value)"
                @click="choose('quality', item.value)"
              >
                {{ item.label }}
              </button>
            </div>
          </section>
        </div>
        <p v-if="adjustment" class="drawing-note" role="status">{{ adjustment }}</p>
        <p v-if="error" class="drawing-error" role="alert">{{ error }}</p>
        <p
          v-if="selected && references > referenceLimit(selected)"
          class="drawing-error"
          role="alert"
        >
          当前模型不支持此参考图数量，请切换模型或移除部分参考图。
        </p>
        <p v-if="remaining === 0" class="drawing-error" role="status">
          今日额度已用完，请明天再试。
        </p>
      </div>
      <footer class="drawing-footer">
        <span>{{ summary }}</span>
        <div>
          <button class="button secondary" type="button" @click="emit('close')">取消</button
          ><button class="button primary" type="submit" :disabled="!valid">完成</button>
        </div>
      </footer>
    </form>
  </dialog>
</template>

<style scoped>
.drawing-dialog {
  width: min(780px, calc(100vw - 32px));
  max-height: calc(100dvh - 40px);
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 22px;
  background: #fff;
  color: var(--ink);
  box-shadow: 0 24px 90px rgb(24 24 27 / 16%);
  overflow: hidden;
}
.drawing-dialog[open] {
  animation: settings-enter 0.24s cubic-bezier(0.2, 0.8, 0.2, 1) both;
}
.drawing-dialog::backdrop {
  background: rgb(24 24 27 / 30%);
  backdrop-filter: blur(3px);
}
.drawing-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr) auto;
  min-width: 0;
  max-height: calc(100dvh - 42px);
}
.drawing-header,
.drawing-body,
.drawing-footer {
  min-width: 0;
}
.drawing-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 24px;
  border-bottom: 1px solid var(--line);
}
.drawing-header > div {
  display: flex;
  align-items: center;
  gap: 12px;
}
.drawing-header h2 {
  margin: 0;
  font-size: 20px;
  letter-spacing: -0.02em;
}
.drawing-symbol {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 13px;
  background: var(--blue-tint);
  color: var(--blue);
}
.drawing-symbol svg {
  width: 21px;
  height: 21px;
}
.drawing-body {
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 24px;
  display: grid;
  gap: 26px;
}
.drawing-group {
  min-width: 0;
}
.drawing-group h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 12px;
  font-size: 13px;
  font-weight: 650;
}
.drawing-group h3 svg {
  width: 17px;
  height: 17px;
  color: var(--muted);
}
.drawing-choice {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  min-width: 0;
  min-height: 44px;
  padding: 10px 13px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  color: var(--ink);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
  transition:
    border-color 0.16s,
    background-color 0.16s,
    transform 0.16s;
}
.drawing-choice:hover:not(:disabled) {
  background: var(--panel);
  border-color: #c6c6cf;
  transform: translateY(-1px);
}
.drawing-choice[aria-pressed='true'],
.drawing-choice[aria-pressed='true']:hover:not(:disabled) {
  color: var(--blue);
  border-color: var(--blue);
  background: var(--blue-tint);
  font-weight: 650;
}
.drawing-choice:focus-visible,
.drawing-custom input:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 3px;
}
.drawing-choice:disabled {
  opacity: 0.42;
  background: var(--panel);
  cursor: not-allowed;
}
.drawing-choice > svg {
  width: 18px;
  height: 18px;
  flex: none;
}
.drawing-models {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.drawing-model {
  justify-content: flex-start;
  min-height: 62px;
  text-align: left;
}
.drawing-model > span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.drawing-model small {
  display: block;
  margin-top: 3px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 450;
}
.drawing-model .model-check {
  margin-left: auto;
  width: 16px;
  height: 16px;
}
.drawing-counts,
.drawing-ratios {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}
.ratio-shape {
  display: inline-block;
  border: 1.6px solid currentColor;
  border-radius: 3px;
  flex: none;
}
.drawing-dual {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
}
.drawing-backgrounds,
.drawing-qualities {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}
.drawing-qualities {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.drawing-note {
  margin: 9px 0 0;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.6;
}
.drawing-custom {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  font-size: 12px;
}
.drawing-custom input {
  width: 90px;
  min-height: 36px;
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: #fff;
  color: var(--ink);
  font: inherit;
}
.drawing-custom > span {
  color: var(--muted);
}
.drawing-error {
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #fff1f0;
  color: #b42318;
  font-size: 12px;
}
.drawing-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 24px;
  border-top: 1px solid var(--line);
}
.drawing-footer > span {
  color: var(--muted);
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.drawing-footer > div {
  display: flex;
  gap: 8px;
  flex: none;
}
.drawing-footer .button {
  min-width: 74px;
}
@keyframes settings-enter {
  from {
    opacity: 0;
    transform: translateY(10px) scale(0.985);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}
@media (max-width: 560px) {
  .drawing-dialog {
    width: calc(100vw - 16px);
    max-height: calc(100dvh - 16px);
    border-radius: 18px;
  }
  .drawing-layout {
    max-height: calc(100dvh - 18px);
  }
  .drawing-header {
    padding: 14px 16px;
  }
  .drawing-header h2 {
    font-size: 18px;
  }
  .drawing-body {
    padding: 18px 16px;
    gap: 22px;
  }
  .drawing-dual {
    grid-template-columns: minmax(0, 1fr);
    gap: 22px;
  }
  .drawing-models {
    grid-template-columns: minmax(0, 1fr);
  }
  .drawing-choice {
    padding: 9px 8px;
    gap: 7px;
    font-size: 12px;
  }
  .drawing-footer {
    padding: 12px 16px max(12px, env(safe-area-inset-bottom));
  }
  .drawing-footer > span {
    max-width: 145px;
  }
}
@media (max-width: 360px) {
  .drawing-ratios {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (prefers-reduced-motion: reduce) {
  .drawing-dialog[open] {
    animation: none;
  }
  .drawing-choice {
    transition: none;
  }
}
</style>
