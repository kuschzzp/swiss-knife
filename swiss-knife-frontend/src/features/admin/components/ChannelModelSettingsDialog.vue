<script setup lang="ts">
import { onMounted, onUnmounted, ref, useId } from 'vue'
import { IconX } from '@tabler/icons-vue'
import StudioCheck from '../../../components/StudioCheck.vue'
import { appendCommonImageSizes, canSuggestCommonImageSizes } from '../../../domain/imageSizes'
import type { CatalogModel, ProtocolCapabilities } from '../types'
import { modelSettingsError } from '../useChannelEditor'

const props = defineProps<{ model: CatalogModel; limits?: ProtocolCapabilities }>()
const emit = defineEmits<{ close: []; apply: [model: CatalogModel] }>()
const titleId = useId()
const dialog = ref<HTMLDialogElement>()
const nameInput = ref<HTMLInputElement>()
const draft = ref({
  ...props.model,
  quality_options: [...props.model.quality_options],
  background_options: [...props.model.background_options],
})
const sizesInput = ref(props.model.sizes.join(', '))
const error = ref('')
const sizeNotice = ref('')
const qualityChoices = [
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
] as const
const backgroundChoices = [
  { value: 'opaque', label: '不透明' },
  { value: 'transparent', label: '透明' },
] as const
let opener: HTMLElement | null = null

function readSizes() {
  return sizesInput.value
    .trim()
    .split(/[，,\s]+/)
    .filter(Boolean)
}
function addCommonSizes() {
  const result = appendCommonImageSizes(props.model.upstream_model, readSizes())
  sizesInput.value = result.sizes.join(', ')
  sizeNotice.value = result.skipped
    ? `已追加 ${result.added} 个尺寸，另有 ${result.skipped} 个尺寸达到上限。`
    : result.added
      ? `已追加 ${result.added} 个尺寸。`
      : '常用画幅已经在列表中。'
}
function toggleOption<T>(options: T[], value: T, checked: boolean) {
  return checked ? [...options, value] : options.filter((option) => option !== value)
}
function apply() {
  const result = { ...draft.value, sizes: readSizes() }
  error.value = modelSettingsError(result, props.limits)
  if (!error.value) emit('apply', result)
}
onMounted(() => {
  opener = document.activeElement as HTMLElement | null
  dialog.value?.showModal()
  nameInput.value?.focus()
})
onUnmounted(() => {
  dialog.value?.close()
  if (opener?.isConnected) opener.focus()
})
</script>

<template>
  <dialog
    ref="dialog"
    class="admin-dialog channel-model-settings-dialog"
    :aria-labelledby="titleId"
    @cancel.prevent="emit('close')"
  >
    <form class="admin-dialog-layout" novalidate @submit.prevent="apply">
      <header class="admin-dialog-header">
        <div class="channel-model-settings-title">
          <h2 :id="titleId">模型高级配置</h2>
          <p>{{ model.upstream_model }}</p>
        </div>
        <button
          type="button"
          class="admin-icon-button"
          aria-label="关闭高级配置"
          @click="emit('close')"
        >
          <IconX />
        </button>
      </header>
      <div class="admin-dialog-body admin-form-fields">
        <label>
          显示名称
          <input ref="nameInput" v-model="draft.name" maxlength="100" required />
        </label>
        <label>
          单次最多张数
          <input
            v-model.number="draft.max_images"
            type="number"
            min="1"
            :max="limits?.max_images ?? 10"
            step="1"
            required
          />
        </label>
        <label class="admin-field-wide">
          可用尺寸
          <input v-model="sizesInput" placeholder="例如 1024x1024, auto" required />
          <small>多个尺寸用逗号分隔。</small>
        </label>
        <div
          v-if="canSuggestCommonImageSizes(model.upstream_model)"
          class="admin-field-wide channel-model-sizes-action"
        >
          <button class="admin-button" type="button" @click="addCommonSizes">追加常用画幅</button>
          <small v-if="sizeNotice" role="status">{{ sizeNotice }}</small>
        </div>
        <StudioCheck
          v-model="draft.supports_reference"
          class="admin-field-wide"
          :disabled="limits?.reference === false && !draft.supports_reference"
        >
          支持参考图
        </StudioCheck>
        <fieldset
          v-if="!limits || limits.quality_options.length || draft.quality_options.length"
          class="admin-capability-group"
        >
          <legend>可选质量</legend>
          <div class="admin-capability-options">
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
          class="admin-capability-group"
        >
          <legend>可选背景</legend>
          <div class="admin-capability-options">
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
        <p v-if="error" class="channel-model-error admin-field-wide" role="alert">{{ error }}</p>
      </div>
      <footer class="admin-dialog-footer">
        <button class="admin-button" type="button" @click="emit('close')">取消</button>
        <button class="admin-button admin-button-primary" type="submit">应用配置</button>
      </footer>
    </form>
  </dialog>
</template>
