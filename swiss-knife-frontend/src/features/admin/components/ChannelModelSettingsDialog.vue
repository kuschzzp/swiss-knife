<script setup lang="ts">
import StudioDialog from '../../../components/StudioDialog.vue'
import { computed, onMounted, onUnmounted, ref, useId } from 'vue'
import { IconPlus, IconX } from '@tabler/icons-vue'
import StudioCheck from '../../../components/StudioCheck.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import StudioToggle from '../../../components/StudioToggle.vue'
import { COMMON_IMAGE_SIZES, MAX_MODEL_IMAGE_SIZES } from '../../../domain/imageSizes'
import type { CatalogModel, ProtocolCapabilities } from '../types'
import { modelSettingsError } from '../useChannelEditor'
import { fieldRule, integerError, textError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import { toastError } from '../../../shared/toasts'

const props = defineProps<{ model: CatalogModel; limits?: ProtocolCapabilities }>()
const emit = defineEmits<{ close: []; apply: [model: CatalogModel] }>()
const titleId = useId()
const visible = ref(false)
const nameInput = ref<{ focus: () => void }>()
const draft = ref({
  ...props.model,
  sizes: [...props.model.sizes],
  quality_options: [...props.model.quality_options],
  background_options: [...props.model.background_options],
  output_formats: [...(props.model.output_formats ?? ['png'])],
  supports_output_compression: props.model.supports_output_compression ?? false,
  complexity_options: [...(props.model.complexity_options ?? [])],
  moderation_options: [...(props.model.moderation_options ?? [])],
  supports_input_fidelity: props.model.supports_input_fidelity ?? false,
  supports_mask: props.model.supports_mask ?? false,
  supports_markup: props.model.supports_markup ?? false,
  supports_custom_size: props.model.supports_custom_size ?? false,
  max_references: props.model.max_references ?? 0,
})
const form = ref<StudioFormHandle>()
const rules = computed(() => ({
  name: fieldRule((value) => textError(value, '模型显示名称', 100)),
  max_images: fieldRule((value) =>
    integerError(value, '单次最多张数', 1, props.limits?.max_images ?? 10),
  ),
  max_references: fieldRule((value) =>
    draft.value.supports_reference
      ? integerError(value, '参考图上限', 0, props.limits?.max_references ?? 16)
      : '',
  ),
  sizes: fieldRule(() =>
    modelSettingsError({ ...draft.value, name: 'model', max_images: 1, max_references: 0 }),
  ),
}))
const sizeNotice = ref('')
const chosenPreset = ref('')
const customWidth = ref<number | undefined>()
const customHeight = ref<number | undefined>()
const presetOptions = computed(() =>
  [
    { value: 'auto', label: '自动 · auto' },
    ...COMMON_IMAGE_SIZES.map(({ ratio, size }) => ({ value: size, label: `${ratio} · ${size}` })),
  ].filter((option) => !draft.value.sizes.includes(option.value)),
)
const presetSize = computed(
  () =>
    presetOptions.value.find(({ value }) => value === chosenPreset.value)?.value ??
    presetOptions.value[0]?.value ??
    '',
)
const qualityChoices = [
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
  { value: 'xhigh', label: '超高' },
  { value: 'max', label: '最高' },
] as const
const backgroundChoices = [
  { value: 'opaque', label: '不透明' },
  { value: 'transparent', label: '透明' },
] as const
const outputFormatChoices = [
  { value: 'png', label: 'PNG' },
  { value: 'webp', label: 'WebP' },
  { value: 'jpeg', label: 'JPEG' },
] as const
const complexityChoices = [
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
] as const
const moderationChoices = [
  { value: 'auto', label: '自动' },
  { value: 'low', label: '低' },
] as const
let opener: HTMLElement | null = null

function toggleOption<T>(options: T[], value: T, checked: boolean) {
  return checked ? [...options, value] : options.filter((option) => option !== value)
}
function addSize(size: string) {
  if (!size) return
  if (draft.value.sizes.includes(size)) {
    sizeNotice.value = '已配置此尺寸。'
    return
  }
  if (draft.value.sizes.length >= MAX_MODEL_IMAGE_SIZES) {
    sizeNotice.value = `每个模型最多配置 ${MAX_MODEL_IMAGE_SIZES} 个尺寸。`
    return
  }
  draft.value.sizes = [...draft.value.sizes, size]
  sizeNotice.value = ''
}
function addCustomSize() {
  const width = customWidth.value
  const height = customHeight.value
  if (
    !Number.isInteger(width) ||
    !Number.isInteger(height) ||
    !width ||
    !height ||
    width < 1 ||
    height < 1 ||
    width > 99999 ||
    height > 99999
  ) {
    sizeNotice.value = '宽度和高度须分别填写 1 至 99999 的整数。'
    return
  }
  addSize(`${width}x${height}`)
  if (!sizeNotice.value) {
    customWidth.value = undefined
    customHeight.value = undefined
  }
}
async function apply() {
  if (!(await form.value?.validate())) return
  const result = {
    ...draft.value,
    sizes: [...draft.value.sizes],
    max_references: draft.value.supports_reference ? draft.value.max_references : 0,
    is_default: draft.value.enabled && draft.value.is_default,
  }
  const error = modelSettingsError(result, props.limits)
  if (error) toastError(error)
  else emit('apply', result)
}
onMounted(() => {
  opener = document.activeElement as HTMLElement | null
  visible.value = true
  nameInput.value?.focus()
})
function handleClose() {
  visible.value = false
  emit('close')
}
onUnmounted(() => {
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <StudioDialog
    append-to-body
    v-model="visible"
    class="channel-model-settings-dialog"
    width="760px"
    align-center
    :close-on-click-modal="false"
    :aria-labelledby="titleId"
    @opened="nameInput?.focus()"
    @close="handleClose"
  >
    <template #header>
      <div class="channel-model-settings-title">
        <h2 :id="titleId">模型能力配置</h2>
        <p>
          {{ model.name }}
          <code v-if="model.upstream_model !== model.name"> · {{ model.upstream_model }}</code>
        </p>
      </div>
    </template>
    <StudioForm
      ref="form"
      :model="draft"
      :rules="rules"
      class="channel-model-settings-body"
      @submit="apply"
    >
      <section class="channel-settings-section" aria-labelledby="model-basic-title">
        <header>
          <h3 id="model-basic-title">基础设置</h3>
        </header>
        <div class="channel-settings-grid">
          <ElFormItem class="channel-settings-field" label="显示名称" prop="name">
            <ElInput ref="nameInput" v-model="draft.name" maxlength="100" required />
          </ElFormItem>
          <div class="channel-settings-field">
            <span>启用状态</span>
            <StudioToggle v-model="draft.enabled">启用此模型</StudioToggle>
          </div>
          <ElFormItem class="channel-settings-field" label="单次最多张数" prop="max_images">
            <ElInput
              v-model.number="draft.max_images"
              type="number"
              min="1"
              :max="limits?.max_images ?? 10"
              step="1"
              required
            />
            <small>协议上限：{{ limits?.max_images ?? 10 }} 张</small>
          </ElFormItem>
          <ElFormItem class="channel-settings-field" label="参考图上限" prop="max_references">
            <ElInput
              v-model.number="draft.max_references"
              type="number"
              min="0"
              :max="limits?.max_references ?? 16"
              step="1"
              :disabled="!draft.supports_reference"
              required
            />
            <small>填 0 表示使用协议默认上限</small>
          </ElFormItem>
        </div>
      </section>

      <section class="channel-settings-section" aria-labelledby="model-input-title">
        <header>
          <h3 id="model-input-title">输入能力</h3>
        </header>
        <div class="channel-settings-options">
          <StudioCheck
            v-model="draft.supports_reference"
            :disabled="limits?.reference === false && !draft.supports_reference"
            >参考图</StudioCheck
          >
          <StudioCheck
            v-model="draft.supports_input_fidelity"
            :disabled="limits?.input_fidelity === false && !draft.supports_input_fidelity"
            >输入保真度</StudioCheck
          >
          <StudioCheck
            v-model="draft.supports_mask"
            :disabled="limits?.mask === false && !draft.supports_mask"
            >遮罩图</StudioCheck
          >
          <StudioCheck
            v-model="draft.supports_markup"
            :disabled="limits?.markup === false && !draft.supports_markup"
            >标记图</StudioCheck
          >
        </div>
      </section>

      <section class="channel-settings-section" aria-labelledby="model-output-title">
        <header>
          <h3 id="model-output-title">输出参数</h3>
        </header>
        <div class="channel-settings-grid">
          <fieldset
            v-if="!limits || limits.quality_options.length || draft.quality_options.length"
            class="channel-settings-choice-group"
          >
            <legend>可选质量</legend>
            <div class="channel-settings-options">
              <StudioCheck
                v-for="option in qualityChoices"
                :key="option.value"
                :model-value="draft.quality_options.includes(option.value)"
                :disabled="
                  Boolean(
                    limits &&
                    !limits.quality_options.includes(option.value) &&
                    !draft.quality_options.includes(option.value),
                  )
                "
                @update:model-value="
                  draft.quality_options = toggleOption(draft.quality_options, option.value, $event)
                "
                >{{ option.label }}</StudioCheck
              >
            </div>
          </fieldset>
          <fieldset
            v-if="!limits || limits.background_options.length || draft.background_options.length"
            class="channel-settings-choice-group"
          >
            <legend>可选背景</legend>
            <div class="channel-settings-options">
              <StudioCheck
                v-for="option in backgroundChoices"
                :key="option.value"
                :model-value="draft.background_options.includes(option.value)"
                :disabled="
                  Boolean(
                    limits &&
                    !limits.background_options.includes(option.value) &&
                    !draft.background_options.includes(option.value),
                  )
                "
                @update:model-value="
                  draft.background_options = toggleOption(
                    draft.background_options,
                    option.value,
                    $event,
                  )
                "
                >{{ option.label }}</StudioCheck
              >
            </div>
          </fieldset>
          <fieldset
            v-if="!limits || limits.output_formats.length || draft.output_formats.length"
            class="channel-settings-choice-group"
          >
            <legend>输出格式</legend>
            <div class="channel-settings-options">
              <StudioCheck
                v-for="option in outputFormatChoices"
                :key="option.value"
                :model-value="draft.output_formats.includes(option.value)"
                :disabled="
                  Boolean(
                    limits &&
                    !limits.output_formats.includes(option.value) &&
                    !draft.output_formats.includes(option.value),
                  )
                "
                @update:model-value="
                  draft.output_formats = toggleOption(draft.output_formats, option.value, $event)
                "
                >{{ option.label }}</StudioCheck
              >
            </div>
          </fieldset>
          <fieldset
            v-if="!limits || limits.complexity_options.length || draft.complexity_options.length"
            class="channel-settings-choice-group"
          >
            <legend>规划复杂度</legend>
            <div class="channel-settings-options">
              <StudioCheck
                v-for="option in complexityChoices"
                :key="option.value"
                :model-value="draft.complexity_options.includes(option.value)"
                :disabled="
                  Boolean(
                    limits &&
                    !limits.complexity_options.includes(option.value) &&
                    !draft.complexity_options.includes(option.value),
                  )
                "
                @update:model-value="
                  draft.complexity_options = toggleOption(
                    draft.complexity_options,
                    option.value,
                    $event,
                  )
                "
                >{{ option.label }}</StudioCheck
              >
            </div>
          </fieldset>
          <fieldset
            v-if="!limits || limits.moderation_options.length || draft.moderation_options.length"
            class="channel-settings-choice-group"
          >
            <legend>内容审核级别</legend>
            <div class="channel-settings-options">
              <StudioCheck
                v-for="option in moderationChoices"
                :key="option.value"
                :model-value="draft.moderation_options.includes(option.value)"
                :disabled="
                  Boolean(
                    limits &&
                    !limits.moderation_options.includes(option.value) &&
                    !draft.moderation_options.includes(option.value),
                  )
                "
                @update:model-value="
                  draft.moderation_options = toggleOption(
                    draft.moderation_options,
                    option.value,
                    $event,
                  )
                "
                >{{ option.label }}</StudioCheck
              >
            </div>
          </fieldset>
          <div class="channel-settings-field channel-settings-compression">
            <StudioCheck
              v-model="draft.supports_output_compression"
              :disabled="limits?.output_compression === false && !draft.supports_output_compression"
              >输出压缩率</StudioCheck
            >
            <small>适用于 WebP / JPEG</small>
          </div>
        </div>
      </section>

      <section class="channel-settings-section" aria-labelledby="model-size-title">
        <header>
          <h3 id="model-size-title">尺寸与画幅</h3>
        </header>
        <StudioCheck
          v-model="draft.supports_custom_size"
          :disabled="limits?.custom_size === false && !draft.supports_custom_size"
          >允许自定义尺寸</StudioCheck
        >
        <ElFormItem prop="sizes"
          ><div class="channel-size-list" aria-label="已配置尺寸">
            <span v-for="size in draft.sizes" :key="size" class="channel-size-chip">
              <code>{{ size === 'auto' ? '自动' : size.replace('x', ' × ') }}</code>
              <ElButton
                link
                class="studio-action"
                :aria-label="`移除尺寸 ${size}`"
                @click="draft.sizes = draft.sizes.filter((item) => item !== size)"
              >
                <IconX aria-hidden="true" />
              </ElButton>
            </span>
            <span v-if="!draft.sizes.length" class="channel-size-empty">还没有配置尺寸。</span>
          </div></ElFormItem
        >
        <div class="channel-size-add">
          <div class="channel-size-preset">
            <StudioSelect
              label="常用画幅"
              :model-value="presetSize"
              :options="presetOptions"
              :disabled="!presetOptions.length || draft.sizes.length >= MAX_MODEL_IMAGE_SIZES"
              @update:model-value="chosenPreset = String($event)"
            />
            <ElButton
              class="admin-button"
              :disabled="!presetOptions.length || draft.sizes.length >= MAX_MODEL_IMAGE_SIZES"
              @click="addSize(presetSize)"
            >
              <IconPlus aria-hidden="true" />添加画幅
            </ElButton>
          </div>
          <div class="channel-size-custom">
            <label
              >宽度<ElInput
                v-model.number="customWidth"
                type="number"
                min="1"
                max="99999"
                step="1"
                inputmode="numeric"
                placeholder="宽"
            /></label>
            <span aria-hidden="true">×</span>
            <label
              >高度<ElInput
                v-model.number="customHeight"
                type="number"
                min="1"
                max="99999"
                step="1"
                inputmode="numeric"
                placeholder="高"
            /></label>
            <ElButton
              class="admin-button"
              :disabled="draft.sizes.length >= MAX_MODEL_IMAGE_SIZES"
              @click="addCustomSize"
            >
              <IconPlus aria-hidden="true" />添加尺寸
            </ElButton>
          </div>
        </div>
        <p class="channel-settings-hint">
          最多 {{ MAX_MODEL_IMAGE_SIZES }} 个尺寸，须符合上游模型限制。
        </p>
        <p v-if="sizeNotice" class="channel-settings-error" role="status">{{ sizeNotice }}</p>
      </section>
    </StudioForm>
    <template #footer>
      <ElButton @click="handleClose">取消</ElButton>
      <ElButton type="primary" @click="apply">应用配置</ElButton>
    </template>
  </StudioDialog>
</template>
