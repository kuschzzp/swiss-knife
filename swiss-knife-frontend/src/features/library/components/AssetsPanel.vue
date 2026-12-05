<script setup lang="ts">
import { useErrorToast, useInfoToast } from '../../../shared/useErrorToast'

/** 私人素材面板只展示表单和卡片；文件生命周期与服务请求由 useAssets 管理。 */
import { ref } from 'vue'
import {
  IconArrowRight,
  IconPhoto,
  IconPhotoPlus,
  IconRefresh,
  IconTrash,
  IconX,
} from '@tabler/icons-vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import { assetKinds, kindLabel } from '../constants'
import { formatBytes } from '../formatters'
import { useAssets } from '../useAssets'
import type { AssetKind, LibraryAsset } from '../types'
import DeleteConfirmation from './DeleteConfirmation.vue'
import { fieldRule, textError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
withDefaults(defineProps<{ compact?: boolean; busy?: boolean }>(), { compact: false, busy: false })
const emit = defineEmits<{ select: [asset: LibraryAsset]; failed: [error: unknown] }>()
const fileInput = ref<HTMLInputElement>()
const form = ref<StudioFormHandle>()
const rules = { name: fieldRule((value) => textError(value, '素材名称', 100)) }
const {
  data,
  loading,
  uploading,
  error,
  success,
  file,
  preview,
  name,
  kind,
  filter,
  selectedDelete,
  deleting,
  deleteError,
  shown,
  uploadAvailable,
  load,
  clearFile,
  chooseFile,
  upload,
  remove,
} = useAssets((cause) => emit('failed', cause))
async function submit() {
  if (uploading.value || !(await form.value?.validate())) return
  await upload()
}
/** 打开删除确认时清除上次错误，避免旧反馈误导本次操作。 */
function confirmDelete(asset: LibraryAsset) {
  selectedDelete.value = asset
  deleteError.value = ''
}

useErrorToast(error)
useInfoToast(success)
useErrorToast(() => (!uploadAvailable.value ? '素材数量已满，请先删除不再需要的图片。' : ''))
</script>
<template>
  <section class="library-assets" :class="{ compact }" aria-label="我的素材">
    <div class="library-assets-intro">
      <span v-if="data" class="library-storage"
        >{{ data.usage.count }} / {{ data.usage.max_count }} 份 ·
        {{ formatBytes(data.usage.bytes) }} / {{ formatBytes(data.usage.max_bytes) }}</span
      >
    </div>
    <StudioForm ref="form" :model="{ name }" :rules="rules" class="library-upload" @submit="submit">
      <ElButton
        link
        class="studio-action library-upload-target"
        :disabled="uploading || !uploadAvailable"
        @click="fileInput?.click()"
      >
        <img v-if="preview" :src="preview" alt="待保存的素材预览" /><span v-else
          ><IconPhotoPlus /><strong>选择一张图片</strong
          ><small>PNG / JPEG / WebP · 10 MB 内</small></span
        >
      </ElButton>
      <input
        ref="fileInput"
        class="file-input"
        type="file"
        accept="image/png,image/jpeg,image/webp"
        aria-label="上传个人素材"
        @change="chooseFile"
      />
      <div class="library-upload-fields">
        <ElFormItem label="素材名称" prop="name"
          ><ElInput
            v-model="name"
            maxlength="100"
            placeholder="例如 旅行照片、常用商品"
            :disabled="uploading"
            required
        /></ElFormItem>
        <ElFormItem label="素材类型" prop="kind"
          ><StudioSelect
            id="library-asset-kind"
            :model-value="kind"
            :options="[...assetKinds]"
            label="素材类型"
            :disabled="uploading"
            @update:model-value="kind = String($event) as AssetKind"
          />
        </ElFormItem>
        <div class="library-upload-actions">
          <ElButton
            link
            v-if="file"
            class="studio-action text-button"
            :disabled="uploading"
            @click="clearFile"
          >
            <IconX />重新选择</ElButton
          ><ElButton
            type="primary"
            native-type="submit"
            :loading="uploading"
            :disabled="!file || !uploadAvailable"
          >
            {{ uploading ? '正在保存…' : '保存到我的素材' }}
          </ElButton>
        </div>
      </div>
    </StudioForm>

    <p v-if="error" class="feedback-actions">
      <ElButton link class="studio-action text-button" @click="load">重新加载</ElButton>
    </p>

    <div class="library-assets-toolbar">
      <ElSegmented
        v-model="filter"
        :options="[{ label: '全部', value: '' }, ...assetKinds]"
        aria-label="素材分类"
      />
      <ElButton
        link
        class="studio-action icon-button"
        aria-label="刷新我的素材"
        :disabled="loading"
        @click="load"
      >
        <IconRefresh />
      </ElButton>
    </div>
    <div v-if="loading" class="library-panel-empty" role="status">正在读取你的素材…</div>
    <div v-else-if="!shown.length" class="library-panel-empty">
      <IconPhoto />
      <p>
        {{ data?.items.length ? '这个分类还没有素材。' : '把常用图片存下来，下次就不用再上传。' }}
      </p>
    </div>
    <div v-else class="library-asset-grid">
      <article v-for="asset in shown" :key="asset.id" class="library-asset-card">
        <ElButton
          link
          class="studio-action library-asset-image"
          :aria-label="`使用素材 ${asset.name}`"
          :disabled="busy"
          @click="emit('select', asset)"
        >
          <img :src="asset.url" :alt="asset.name" loading="lazy" /><span
            >用作参考 <IconArrowRight
          /></span>
        </ElButton>
        <div>
          <strong>{{ asset.name }}</strong><span
            >{{ kindLabel(asset.kind) }} · {{ formatBytes(asset.size_bytes) }}</span
          ><ElButton
            link
            class="studio-action icon-button"
            :aria-label="`删除素材 ${asset.name}`"
            @click="confirmDelete(asset)"
          >
            <IconTrash />
          </ElButton>
        </div>
      </article>
    </div>
    <DeleteConfirmation
      v-if="selectedDelete"
      :name="selectedDelete.name"
      description="图片将从个人素材中删除，引用它的配方会提示重新选择参考图。已提交的生成任务不受影响。"
      :busy="deleting"
      :error="deleteError"
      @close="selectedDelete = null"
      @confirm="remove"
    />
  </section>
</template>
<style scoped>
.library-assets {
  display: grid;
  gap: 22px;
}
.library-assets-intro {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 20px;
}
.library-assets-intro h2 {
  font-size: 20px;
  font-weight: 600;
}
.library-assets-intro p {
  max-width: 590px;
  margin-top: 7px;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.8;
}
.library-storage {
  color: var(--muted);
  font-size: 12px;
  white-space: nowrap;
}
.library-upload {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr);
  gap: 28px;
  padding: 24px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
}
.library-upload-target {
  min-height: 160px;
  overflow: hidden;
  padding: 0;
  border: 1px dashed #cad4d5;
  border-radius: 12px;
  background: #f7f8f8;
  color: var(--blue);
}
.library-upload-target :deep(> span > span) {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 18px;
}
.library-upload-target strong {
  font-size: 14px;
  font-weight: 550;
}
.library-upload-target small {
  font-size: 11px;
  color: var(--muted);
}
.library-upload-target svg {
  width: 25px;
  height: 25px;
}
.library-upload-target img {
  width: 100%;
  height: 150px;
  object-fit: contain;
}
.library-upload-fields {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(120px, 0.5fr);
  gap: 15px;
  align-content: center;
}
.library-upload-fields :is(label, .library-upload-fields > div) {
  min-width: 0;
}
.library-upload-fields label {
  display: grid;
  gap: 8px;
  color: #556367;
  font-size: 14px;
}
.library-upload-fields > div > label {
  margin-bottom: 8px;
}
.library-upload-fields input {
  min-width: 0;
  width: 100%;
  min-height: 40px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
  color: var(--ink);
  background: #fff;
  font: inherit;
  font-size: 13px;
}
.library-upload-actions {
  grid-column: 1/-1;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 14px;
}
.library-upload-actions .text-button {
  font-size: 13px;
}
.library-panel-message {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 11px 14px;
  border-radius: 9px;
  color: #7a6c47;
  background: #fffbef;
  font-size: 14px;
}
.library-panel-message.error {
  color: #b03c53;
  background: #fff2f5;
}
.library-panel-message.success {
  color: #28786a;
  background: #edf9f5;
}
.library-assets-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.library-kind-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.library-kind-chips button {
  padding: 6px 11px;
  border: 1px solid transparent;
  border-radius: 8px;
  color: var(--muted);
  background: none;
  font-size: 13px;
}
.library-kind-chips button[aria-pressed='true'] {
  color: var(--blue);
  border-color: #dbe5e5;
  background: var(--blue-tint);
}
.library-panel-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 13px;
  min-height: 210px;
  border: 1px solid var(--line);
  border-radius: 10px;
  color: var(--muted);
  text-align: center;
  font-size: 14px;
}
.library-panel-empty svg {
  width: 27px;
  height: 27px;
}
.library-asset-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
}
.library-asset-card {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
}
.library-asset-image {
  position: relative;
  display: block;
  width: 100%;
  height: 210px;
  padding: 0;
  overflow: hidden;
  border: 0;
  background: repeating-conic-gradient(#f2f4f6 0 25%, #fff 0 50%) 0 / 16px 16px;
}
.library-asset-image img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.library-asset-image :deep(> span > span) {
  position: absolute;
  bottom: 8px;
  right: 8px;
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border-radius: 6px;
  color: #275565;
  background: #fffffff0;
  font-size: 12px;
}
.library-asset-image :deep(> span > span svg) {
  width: 12px;
  height: 12px;
}
.library-asset-card > div {
  position: relative;
  display: grid;
  gap: 5px;
  padding: 13px 40px 13px 13px;
}
.library-asset-card strong {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 14px;
}
.library-asset-card > div > span {
  font-size: 12px;
  color: var(--muted);
}
.library-asset-card .icon-button {
  position: absolute;
  right: 5px;
  top: 12px;
  width: 30px;
  height: 30px;
  min-height: 30px;
  color: var(--muted);
}
.library-asset-card .icon-button svg {
  width: 14px;
  height: 14px;
}
.compact .library-asset-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.compact .library-assets-intro {
  align-items: flex-start;
  flex-direction: column;
  gap: 8px;
}
.compact .library-upload {
  grid-template-columns: 150px minmax(0, 1fr);
  padding: 16px;
  gap: 16px;
}
@media (max-width: 1000px) {
  .library-asset-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .library-assets-intro {
    align-items: flex-start;
    flex-direction: column;
    gap: 8px;
  }
}
@media (max-width: 680px) {
  .library-upload,
  .compact .library-upload {
    grid-template-columns: minmax(0, 1fr);
  }
  .library-upload-target {
    min-height: 110px;
  }
  .library-upload-fields {
    grid-template-columns: minmax(0, 1fr);
  }
  .library-upload-fields input {
    font-size: 16px;
  }
  .library-upload-actions {
    justify-content: flex-start;
  }
  .library-asset-grid,
  .compact .library-asset-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
  .library-asset-image {
    height: 140px;
  }
}
</style>
