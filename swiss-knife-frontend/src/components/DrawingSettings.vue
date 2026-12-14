<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'
import StudioDialog from './StudioDialog.vue'

/**
 * 画图设置弹窗：在局部副本编辑参数，只有确认后才发送给父组件。
 * 四项公共设置固定开放，模型切换保留用户选择；只按剩余额度限制数量。
 */
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { IconAdjustmentsHorizontal } from '@tabler/icons-vue'
import {
  available as optionsAvailable,
  countLimit as optionsCountLimit,
  normalizeOptions,
  referenceLimit,
  ratio,
  selectOption,
  supportsCompression,
  supportsComplexity,
  supportsInputFidelity,
  supportsMarkup,
  supportsMask,
  supportsModeration,
  supportsOutputFormat,
  type SettingField,
} from '../domain/generation'
import type {
  DrawingOptions,
  ImageBackground,
  ImageComplexity,
  ImageInputFidelity,
  ImageModeration,
  ImageOutputFormat,
  ImageQuality,
  Model,
} from '../api'
import StudioSelect from './StudioSelect.vue'
import DrawingImageUpload from './DrawingImageUpload.vue'
import { imageRatioChoices } from '../domain/imageSizes'
import { validateMaskMarkup } from '../features/generation/references'
import { fieldRule, integerError } from '../shared/form'
import type { StudioFormHandle } from '../shared/form'

const props = defineProps<{
  value: DrawingOptions
  models: Model[]
  remaining: number | null
  hasReference?: boolean
  referenceCount?: number
  mask?: File | null
  markup?: File | null
}>()
const emit = defineEmits<{
  close: []
  apply: [options: DrawingOptions, mask: File | null, markup: File | null]
}>()
const visible = ref(false)
// 父级草稿还含文件、只读首图getter等状态，弹窗只复制参数，避免保存时回写这些字段。
const {
  model,
  size,
  count,
  quality,
  background,
  output_format,
  output_compression,
  complexity,
  moderation,
  input_fidelity,
} = props.value
const draft = reactive<DrawingOptions>({
  model,
  size,
  count,
  quality,
  background,
  output_format,
  output_compression,
  complexity,
  moderation,
  input_fidelity,
})
const maskFile = ref<File | null>(props.mask ?? null)
const markupFile = ref<File | null>(props.markup ?? null)
const compressionInput = ref(
  draft.output_compression === null ? '' : String(draft.output_compression),
)
const error = ref('')
const form = ref<StudioFormHandle>()
const rules = {
  model: fieldRule(() => (selected.value ? '' : '请选择生图模型。')),
  count: fieldRule(() => integerError(draft.count, '生成张数', 1, countLimit.value)),
  output_compression: fieldRule(() => {
    const problem =
      canCompress.value && compressionInput.value.trim()
        ? integerError(Number(compressionInput.value), '输出压缩率', 0, 100)
        : ''
    if (problem) advancedOpen.value = ['advanced']
    return problem
  }),
}
const selected = computed(() => props.models.find((model) => String(model.id) === draft.model))
const references = computed(() => props.referenceCount ?? Number(!!props.hasReference))
const qualities: { value: ImageQuality; label: string }[] = [
  { value: 'auto', label: '自动' },
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
  { value: 'xhigh', label: '超高' },
  { value: 'max', label: '最高' },
]
const backgrounds: { value: ImageBackground; label: string }[] = [
  { value: 'auto', label: '默认' },
  { value: 'opaque', label: '不透明' },
  { value: 'transparent', label: '透明' },
]
const outputFormats: { value: ImageOutputFormat; label: string }[] = [
  { value: 'png', label: 'PNG' },
  { value: 'webp', label: 'WebP' },
  { value: 'jpeg', label: 'JPEG' },
]
const complexities: { value: ImageComplexity; label: string }[] = [
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
]
const moderations: { value: ImageModeration; label: string }[] = [
  { value: 'auto', label: '自动' },
  { value: 'low', label: '低' },
]
const inputFidelities: { value: ImageInputFidelity; label: string }[] = [
  { value: 'high', label: '高' },
  { value: 'low', label: '低' },
]
const canCompress = computed(
  () => supportsCompression(selected.value) && ['webp', 'jpeg'].includes(draft.output_format),
)
const canComplexity = computed(() => (selected.value?.complexity_options?.length ?? 0) > 0)
const canModeration = computed(() => (selected.value?.moderation_options?.length ?? 0) > 0)
const canInputFidelity = computed(() => supportsInputFidelity(selected.value))
const canMask = computed(() => supportsMask(selected.value) && references.value > 0)
const canMarkup = computed(() => supportsMarkup(selected.value) && references.value > 0)
const advancedSummary = computed(() =>
  [
    draft.output_format.toUpperCase(),
    draft.output_compression === null ? '' : `压缩 ${draft.output_compression}`,
    draft.complexity ? `规划 ${draft.complexity}` : '',
    draft.moderation === 'auto' ? '' : `审核 ${draft.moderation}`,
    draft.input_fidelity ? `保真 ${draft.input_fidelity}` : '',
    maskFile.value ? '遮罩图' : '',
    markupFile.value ? '标记图' : '',
  ]
    .filter(Boolean)
    .join(' · '),
)
const advancedOpen = ref<string[]>(
  draft.output_format !== 'png' ||
    draft.output_compression !== null ||
    draft.complexity !== null ||
    draft.moderation !== 'auto' ||
    draft.input_fidelity !== null ||
    maskFile.value ||
    markupFile.value
    ? ['advanced']
    : [],
)
let opener: HTMLElement | null = null

function candidate<K extends SettingField>(field: K, value: DrawingOptions[K]) {
  return selectOption(selected.value, draft, references.value, field, value, props.remaining)
}
function available<K extends SettingField>(field: K, value: DrawingOptions[K]) {
  return candidate(field, value) !== null
}
const countLimit = computed(() =>
  optionsCountLimit(selected.value, draft, references.value, props.remaining),
)
const valid = computed(
  () =>
    !!selected.value &&
    draft.count <= countLimit.value &&
    optionsAvailable(selected.value, draft, references.value),
)
// 常用比例固定存在；汇总自定义画幅及当前值，切换模型不会让比例选项消失或禁用。
const ratios = computed(() =>
  imageRatioChoices([...props.models.flatMap((model) => model.sizes), draft.size]),
)
const currentRatio = computed(() => ratio(draft.size))
const countOptions = computed(() =>
  Array.from({ length: 10 }, (_, index) => ({
    value: index + 1,
    label: `${index + 1} 张`,
    disabled: !available('count', index + 1),
  })),
)
const ratioOptions = computed(() =>
  ratios.value.map((item) => ({
    value: item.value,
    label: item.value === 'auto' ? '自动' : item.value,
  })),
)
const limitHint = computed(() =>
  props.remaining === null
    ? '每次最多生成 10 张'
    : `每次最多生成 10 张 · 当前可用 ${props.remaining} 张`,
)
const summary = computed(
  () =>
    `${selected.value?.name || '未选择模型'} · ${draft.size === 'auto' ? '自动比例' : currentRatio.value} · ${draft.count} 张${advancedSummary.value ? ` · ${advancedSummary.value}` : ''}`,
)

/** 仅在打开时修正非法旧值；模型、目录及参考图变化不再重置设置。 */
function initializeOptions() {
  Object.assign(draft, normalizeOptions(selected.value, draft, references.value, props.remaining))
  compressionInput.value = draft.output_compression === null ? '' : String(draft.output_compression)
  error.value = ''
}
watch(
  () => draft.model,
  () => {
    error.value = ''
  },
)

/** 一次只应用所选字段，不联动改写其他字段；点击完成才修改父级草稿。 */
function choose<K extends SettingField>(field: K, value: DrawingOptions[K]) {
  const next = candidate(field, value)
  if (!next) return false
  Object.assign(draft, next)
  error.value = ''
  return true
}
/** 每个常用比例都有全站默认像素，不按当前模型过滤候选。 */
function chooseRatio(value: string) {
  if (value === currentRatio.value && available('size', draft.size)) return
  const size = ratios.value
    .find((item) => item.value === value)
    ?.sizes.find((size) => available('size', size))
  if (size) choose('size', size)
}
/** 切换输出格式时自动解除不兼容的透明背景和压缩率，避免提交必然失败的组合。 */
function chooseFormat(value: ImageOutputFormat) {
  if (!choose('output_format', value)) return
  if (draft.background === 'transparent' && !['png', 'webp'].includes(value))
    draft.background = 'auto'
  if (draft.output_compression !== null && !['webp', 'jpeg'].includes(value)) {
    draft.output_compression = null
    compressionInput.value = ''
  }
}
/** 透明背景只能输出 PNG/WebP；当前格式不支持时优先切换格式而不是静默忽略。 */
function chooseBackground(value: ImageBackground) {
  if (!choose('background', value)) return
  if (
    value === 'transparent' &&
    !['png', 'webp'].includes(draft.output_format) &&
    supportsOutputFormat(selected.value, 'png')
  )
    draft.output_format = 'png'
}
function updateCompression() {
  if (!compressionInput.value.trim()) {
    draft.output_compression = null
    error.value = ''
    return
  }
  const value = Number(compressionInput.value)
  const problem = integerError(value, '输出压缩率', 0, 100)
  if (problem) {
    draft.output_compression = null
    error.value = problem
    return
  }
  draft.output_compression = value
  error.value = ''
}
function pickMask(file: File | null) {
  if (file) markupFile.value = null
  maskFile.value = file
  error.value = validateMaskMarkup(maskFile.value, markupFile.value)
}
function pickMarkup(file: File | null) {
  if (file) maskFile.value = null
  markupFile.value = file
  error.value = validateMaskMarkup(maskFile.value, markupFile.value)
}
/** 最后再次校验组合与额度，只有合法副本才能通过 apply 事件提交。 */
async function apply() {
  if (!(await form.value?.validate())) return
  if (canCompress.value) updateCompression()
  const extraProblem = validateMaskMarkup(maskFile.value, markupFile.value)
  if (extraProblem) {
    error.value = extraProblem
    return
  }
  if ((maskFile.value || markupFile.value) && !references.value) {
    error.value = '使用遮罩图或标记图前请先添加参考图。'
    return
  }
  if (!valid.value) {
    error.value =
      props.remaining === 0
        ? '今日额度已用完，请明天再试。'
        : '请检查生成数量、画图设置或参考图数量。'
    return
  }
  emit('apply', { ...draft }, maskFile.value, markupFile.value)
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  initializeOptions()
  visible.value = true
})
onUnmounted(() => {
  if (opener?.isConnected) opener.focus()
})

useErrorToast(error)
useErrorToast(() =>
  selected.value && references.value > referenceLimit(selected.value)
    ? '当前模型不支持此参考图数量，请切换模型或移除部分参考图。'
    : '',
)
useErrorToast(() => (props.remaining === 0 ? '今日额度已用完，请明天再试。' : ''))
</script>

<template>
  <StudioDialog
    append-to-body
    v-model="visible"
    class="drawing-dialog"
    width="640px"
    align-center
    :close-on-click-modal="false"
    aria-labelledby="drawing-title"
    @close="emit('close')"
  >
    <template #header>
      <div class="drawing-header">
        <div>
          <span class="drawing-symbol"><IconAdjustmentsHorizontal /></span>
          <h2 id="drawing-title">画图设置</h2>
        </div>
      </div>
    </template>
    <StudioForm ref="form" :model="draft" :rules="rules" class="drawing-layout" @submit="apply">
      <div class="drawing-body">
        <div class="drawing-basic-grid">
          <ElFormItem label="生成模型" prop="model" class="drawing-model">
            <StudioSelect
              v-model="draft.model"
              label="生图模型"
              :options="
                models.map((model) => ({
                  value: String(model.id),
                  label: `${model.name}〔${model.channel_display_name || '默认'}〕`,
                }))
              "
              placeholder="请选择模型"
            />
          </ElFormItem>
          <ElFormItem label="生成数量" prop="count">
            <StudioSelect
              :model-value="draft.count"
              label="生成数量"
              :options="countOptions"
              :filterable="false"
              aria-describedby="drawing-count-hint"
              @update:model-value="choose('count', Number($event))"
            />
          </ElFormItem>
          <ElFormItem label="画面比例" prop="size">
            <StudioSelect
              :model-value="currentRatio"
              label="画面比例"
              :options="ratioOptions"
              :filterable="false"
              @update:model-value="chooseRatio(String($event))"
            />
          </ElFormItem>
          <ElFormItem label="背景" prop="background">
            <StudioSelect
              :model-value="draft.background"
              label="背景"
              :options="backgrounds"
              @update:model-value="chooseBackground($event as ImageBackground)"
            />
          </ElFormItem>
          <ElFormItem label="图像质量" prop="quality">
            <StudioSelect
              :model-value="draft.quality"
              label="图像质量"
              :options="qualities"
              @update:model-value="choose('quality', $event as ImageQuality)"
            />
          </ElFormItem>
        </div>
        <p id="drawing-count-hint" class="drawing-limit">{{ limitHint }}</p>
        <ElCollapse v-model="advancedOpen" class="drawing-advanced">
          <ElCollapseItem name="advanced">
            <template #title>
              <span class="drawing-advanced-title">高级参数</span>
              <span class="drawing-advanced-summary">{{ advancedSummary }}</span>
            </template>
            <div class="drawing-advanced-grid">
              <ElFormItem label="输出格式" prop="output_format">
                <ElSelect
                  :model-value="draft.output_format"
                  aria-label="输出格式"
                  @update:model-value="chooseFormat($event)"
                >
                  <ElOption
                    v-for="item in outputFormats"
                    :key="item.value"
                    :value="item.value"
                    :label="item.label"
                    :disabled="!supportsOutputFormat(selected, item.value)"
                  />
                </ElSelect>
              </ElFormItem>
              <ElFormItem label="输出压缩率" prop="output_compression">
                <ElInput
                  v-model="compressionInput"
                  type="number"
                  min="0"
                  max="100"
                  step="1"
                  inputmode="numeric"
                  placeholder="默认（0–100）"
                  :disabled="!canCompress"
                  @input="updateCompression"
                />
              </ElFormItem>
              <ElFormItem label="规划复杂度" prop="complexity">
                <ElSelect
                  :model-value="draft.complexity ?? ''"
                  aria-label="规划复杂度"
                  placeholder="自动"
                  :disabled="!canComplexity"
                  @update:model-value="draft.complexity = $event || null"
                >
                  <ElOption value="" label="自动" />
                  <ElOption
                    v-for="item in complexities"
                    :key="item.value"
                    :value="item.value"
                    :label="item.label"
                    :disabled="!supportsComplexity(selected, item.value)"
                  />
                </ElSelect>
              </ElFormItem>
              <ElFormItem label="内容审核" prop="moderation">
                <ElSelect
                  v-model="draft.moderation"
                  aria-label="内容审核"
                  :disabled="!canModeration"
                >
                  <ElOption
                    v-for="item in moderations"
                    :key="item.value"
                    :value="item.value"
                    :label="item.label"
                    :disabled="!supportsModeration(selected, item.value)"
                  />
                </ElSelect>
              </ElFormItem>
              <ElFormItem label="输入保真度" prop="input_fidelity">
                <ElSelect
                  :model-value="draft.input_fidelity ?? ''"
                  aria-label="输入保真度"
                  placeholder="默认"
                  :disabled="!canInputFidelity"
                  @update:model-value="draft.input_fidelity = $event || null"
                >
                  <ElOption value="" label="默认" />
                  <ElOption
                    v-for="item in inputFidelities"
                    :key="item.value"
                    :value="item.value"
                    :label="item.label"
                  />
                </ElSelect>
              </ElFormItem>
            </div>
            <div class="drawing-advanced-files">
              <DrawingImageUpload
                kind="mask"
                :file="maskFile"
                :disabled="!canMask"
                :disabled-reason="!references ? '请先添加参考图' : '当前模型不支持遮罩图'"
                @change="pickMask"
              />
              <DrawingImageUpload
                kind="markup"
                :file="markupFile"
                :disabled="!canMarkup"
                :disabled-reason="!references ? '请先添加参考图' : '当前模型不支持标记图'"
                @change="pickMarkup"
              />
            </div>
            <p class="drawing-note">
              遮罩图与标记图二选一，尺寸需与第一张参考图一致。灰色字段表示当前模型或输出格式不支持。
            </p>
          </ElCollapseItem>
        </ElCollapse>
      </div>
    </StudioForm>
    <template #footer>
      <div class="drawing-footer">
        <span :title="summary">{{ summary }}</span>
        <div>
          <ElButton @click="emit('close')">取消</ElButton>
          <ElButton type="primary" :disabled="!valid" @click="apply">完成</ElButton>
        </div>
      </div>
    </template>
  </StudioDialog>
</template>

<style scoped>
.drawing-layout {
  display: block;
  min-width: 0;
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
  padding: 0;
}
.drawing-header > div {
  display: flex;
  align-items: center;
  gap: 10px;
}
.drawing-header h2 {
  margin: 0;
  font-size: 18px;
  letter-spacing: -0.02em;
}
.drawing-symbol {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: var(--control-radius);
  background: var(--accent-tint);
  color: var(--accent);
}
.drawing-symbol svg {
  width: 21px;
  height: 21px;
}
.drawing-body {
  padding: 0;
}
.drawing-basic-grid,
.drawing-advanced-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px 20px;
}
.drawing-model {
  grid-column: 1 / -1;
}
.drawing-layout :deep(.el-form-item__label) {
  margin-bottom: 7px;
  font-size: 13px;
}
.drawing-limit {
  margin: 10px 0 18px;
  color: var(--muted);
  font-size: 12px;
}
.drawing-advanced {
  border-bottom: 0;
  --el-collapse-header-height: 48px;
  --el-collapse-header-bg-color: transparent;
  --el-collapse-content-bg-color: transparent;
}
.drawing-advanced :deep(.el-collapse-item__header) {
  border-bottom: 0;
}
.drawing-advanced :deep(.el-collapse-item__title) {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.drawing-advanced-title {
  flex: none;
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
}
.drawing-advanced-summary {
  min-width: 0;
  overflow: hidden;
  color: var(--muted);
  font-size: 12px;
  font-weight: 400;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.drawing-advanced :deep(.el-collapse-item__wrap) {
  border-bottom: 0;
}
.drawing-advanced :deep(.el-collapse-item__content) {
  padding: 8px 0 0;
}
.drawing-advanced-files {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px;
  margin-top: 20px;
}
.drawing-note {
  margin: 12px 0 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}
.drawing-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  min-width: 0;
  padding: 0;
}
.drawing-footer > span {
  text-align: left;
  color: var(--muted);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.drawing-footer > div {
  display: flex;
  gap: 8px;
  flex: none;
}
.drawing-footer .el-button {
  min-width: 74px;
}
@media (max-width: 560px) {
  .drawing-basic-grid,
  .drawing-advanced-grid {
    gap: 16px 12px;
  }
  .drawing-advanced-files {
    gap: 16px;
  }
  .drawing-footer {
    flex-wrap: wrap;
    gap: 10px;
  }
  .drawing-footer > span {
    width: 100%;
  }
  .drawing-footer > div {
    margin-left: auto;
  }
}
@media (max-width: 400px) {
  .drawing-advanced-grid,
  .drawing-advanced-files {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
