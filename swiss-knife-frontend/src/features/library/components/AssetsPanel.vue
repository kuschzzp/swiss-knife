<script setup lang="ts">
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
withDefaults(defineProps<{ compact?: boolean; busy?: boolean }>(), { compact: false, busy: false })
const emit = defineEmits<{ select: [asset: LibraryAsset]; failed: [error: unknown] }>()
const fileInput = ref<HTMLInputElement>()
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
/** 打开删除确认时清除上次错误，避免旧反馈误导本次操作。 */
function confirmDelete(asset: LibraryAsset) {
  selectedDelete.value = asset
  deleteError.value = ''
}
</script>
<template>
  <section class="library-assets" :class="{ compact }" aria-label="我的素材">
    <div class="library-assets-intro">
      <div>
        <h2>常用的图片，留在手边</h2>
        <p>人物、商品、场景与姿势参考仅自己可见，手动保存后不会随七日生成记录清理。</p>
      </div>
      <span v-if="data" class="library-storage"
        >{{ data.usage.count }} / {{ data.usage.max_count }} 份 ·
        {{ formatBytes(data.usage.bytes) }} / {{ formatBytes(data.usage.max_bytes) }}</span
      >
    </div>
    <form class="library-upload" novalidate @submit.prevent="upload">
      <button
        class="library-upload-target"
        type="button"
        :disabled="uploading || !uploadAvailable"
        @click="fileInput?.click()"
      >
        <img v-if="preview" :src="preview" alt="待保存的素材预览" /><span v-else
          ><IconPhotoPlus /><strong>选择一张图片</strong
          ><small>PNG / JPEG / WebP · 10 MB 内</small></span
        >
      </button>
      <input
        ref="fileInput"
        class="file-input"
        type="file"
        accept="image/png,image/jpeg,image/webp"
        aria-label="上传个人素材"
        @change="chooseFile"
      />
      <div class="library-upload-fields">
        <label
          >素材名称<input
            v-model="name"
            maxlength="100"
            placeholder="例如 旅行照片、常用商品"
            :disabled="uploading"
            required
        /></label>
        <div>
          <label for="library-asset-kind">素材类型</label
          ><StudioSelect
            id="library-asset-kind"
            :model-value="kind"
            :options="[...assetKinds]"
            label="素材类型"
            :disabled="uploading"
            @update:model-value="kind = String($event) as AssetKind"
          />
        </div>
        <div class="library-upload-actions">
          <button
            v-if="file"
            class="text-button"
            type="button"
            :disabled="uploading"
            @click="clearFile"
          >
            <IconX />重新选择</button
          ><button
            class="button primary"
            type="submit"
            :disabled="uploading || !file || !uploadAvailable"
          >
            {{ uploading ? '正在保存…' : '保存到我的素材' }}
          </button>
        </div>
      </div>
    </form>
    <p v-if="!uploadAvailable" class="library-panel-message" role="status">
      素材数量已满，请先删除不再需要的图片。
    </p>
    <p v-if="error" class="library-panel-message error" role="alert">
      {{ error }}<button class="text-button" type="button" @click="load">重新加载</button>
    </p>
    <p v-if="success" class="library-panel-message success" role="status">{{ success }}</p>
    <div class="library-assets-toolbar">
      <div class="library-kind-chips" role="group" aria-label="素材分类">
        <button type="button" :aria-pressed="filter === ''" @click="filter = ''">全部</button
        ><button
          v-for="item in assetKinds"
          :key="item.value"
          type="button"
          :aria-pressed="filter === item.value"
          @click="filter = item.value"
        >
          {{ item.label }}
        </button>
      </div>
      <button
        class="icon-button"
        type="button"
        aria-label="刷新我的素材"
        :disabled="loading"
        @click="load"
      >
        <IconRefresh />
      </button>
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
        <button
          type="button"
          class="library-asset-image"
          :aria-label="`使用素材 ${asset.name}`"
          :disabled="busy"
          @click="emit('select', asset)"
        >
          <img :src="asset.url" :alt="asset.name" loading="lazy" /><span
            >用作参考 <IconArrowRight
          /></span>
        </button>
        <div>
          <strong>{{ asset.name }}</strong><span
            >{{ kindLabel(asset.kind) }} · {{ formatBytes(asset.size_bytes) }}</span
          ><button
            class="icon-button"
            type="button"
            :aria-label="`删除素材 ${asset.name}`"
            @click="confirmDelete(asset)"
          >
            <IconTrash />
          </button>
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
  justify-content: space-between;
  gap: 20px;
}
.library-assets-intro h2 {
  font-size: 18px;
  font-weight: 650;
}
.library-assets-intro p {
  max-width: 590px;
  margin-top: 7px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.8;
}
.library-storage {
  color: #7a8799;
  font-size: 10px;
  white-space: nowrap;
}
.library-upload {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr);
  gap: 24px;
  padding: 22px;
  border: 1px solid var(--line);
  border-radius: 17px;
  background: #fff;
}
.library-upload-target {
  min-height: 150px;
  overflow: hidden;
  padding: 0;
  border: 1px dashed #c8d8e8;
  border-radius: 12px;
  background: #f7faff;
  color: var(--blue);
}
.library-upload-target > span {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 18px;
}
.library-upload-target strong {
  font-size: 12px;
  font-weight: 550;
}
.library-upload-target small {
  font-size: 9px;
  color: #8392a8;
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
  color: #5d6a7e;
  font-size: 12px;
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
  border-radius: 11px;
  color: var(--ink);
  background: #fbfcfd;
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
  font-size: 11px;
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
  font-size: 12px;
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
  color: #738094;
  background: none;
  font-size: 11px;
}
.library-kind-chips button[aria-pressed='true'] {
  color: var(--blue);
  border-color: #d3e4f7;
  background: var(--blue-tint);
}
.library-panel-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 13px;
  min-height: 180px;
  border: 1px dashed var(--line);
  border-radius: 15px;
  color: #8995a5;
  text-align: center;
  font-size: 12px;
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
  border-radius: 14px;
  background: #fff;
}
.library-asset-image {
  position: relative;
  display: block;
  width: 100%;
  height: 180px;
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
.library-asset-image > span {
  position: absolute;
  bottom: 8px;
  right: 8px;
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border-radius: 6px;
  color: #43556e;
  background: #fffffff0;
  font-size: 10px;
}
.library-asset-image > span svg {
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
  font-size: 12px;
}
.library-asset-card > div > span {
  font-size: 10px;
  color: #8a95a4;
}
.library-asset-card .icon-button {
  position: absolute;
  right: 5px;
  top: 12px;
  width: 30px;
  height: 30px;
  min-height: 30px;
  color: #9b8790;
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
