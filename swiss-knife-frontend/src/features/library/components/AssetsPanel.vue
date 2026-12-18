<script setup lang="ts">
/** 素材浏览优先；批量上传独立呈现，成功文件不随重试重复提交。 */
import { ref } from 'vue'
import { IconPhoto, IconPhotoPlus, IconRefresh, IconSearch } from '@tabler/icons-vue'
import { useErrorToast, useInfoToast } from '../../../shared/useErrorToast'
import StudioSelect from '../../../components/StudioSelect.vue'
import StudioDialog from '../../../components/StudioDialog.vue'
import ImageViewer from '../../../components/ImageViewer.vue'
import { assetKinds, kindLabel } from '../constants'
import { formatBytes } from '../formatters'
import { useAssets } from '../useAssets'
import type { AssetKind, LibraryAsset } from '../types'
import DeleteConfirmation from './DeleteConfirmation.vue'

withDefaults(defineProps<{ compact?: boolean; busy?: boolean }>(), { compact: false, busy: false })
const emit = defineEmits<{ select: [asset: LibraryAsset]; failed: [error: unknown] }>()
const fileInput = ref<HTMLInputElement>()
const uploadOpen = ref(false)
const preview = ref<LibraryAsset | null>(null)
const {
  data,
  loading,
  uploading,
  error,
  success,
  queue,
  pending,
  completed,
  kind,
  filter,
  query,
  selectedDelete,
  deleting,
  deleteError,
  shown,
  uploadAvailable,
  load,
  removeQueued,
  clearQueue,
  chooseFile,
  upload,
  remove,
} = useAssets((cause) => emit('failed', cause))
function confirmDelete(asset: LibraryAsset) {
  selectedDelete.value = asset
  deleteError.value = ''
}
function beforeClose(done: () => void) {
  if (!uploading.value) done()
}
function finishClose() {
  // 完成项可释放预览；未完成项保留，避免关闭弹窗丢掉命名。
  if (queue.value.length && queue.value.every((item) => item.status === 'done')) clearQueue()
}
function clearFilters() {
  query.value = ''
  filter.value = ''
}
useErrorToast(error)
useInfoToast(success)
</script>

<template>
  <section class="library-assets" :class="{ compact }" aria-label="我的素材">
    <div class="assets-toolbar">
      <ElInput
        v-model="query"
        :prefix-icon="IconSearch"
        clearable
        aria-label="搜索我的素材"
        placeholder="搜索素材名称"
      />
      <StudioSelect
        :model-value="filter"
        :options="[{ label: '全部分类', value: '' }, ...assetKinds]"
        label="筛选素材分类"
        placeholder="全部分类"
        @update:model-value="filter = String($event)"
      />
      <ElButton :disabled="loading || uploading" aria-label="刷新我的素材" @click="load"
        ><IconRefresh
      /></ElButton>
      <ElButton
        type="primary"
        class="assets-upload-button"
        :disabled="!uploadAvailable && !queue.length"
        @click="uploadOpen = true"
        ><IconPhotoPlus />上传素材</ElButton
      >
    </div>
    <div v-if="data" class="assets-storage" aria-label="素材空间用量">
      <span>{{ data.usage.count }} / {{ data.usage.max_count }} 张</span
      ><span>{{ formatBytes(data.usage.bytes) }} / {{ formatBytes(data.usage.max_bytes) }}</span
      ><span v-if="!uploadAvailable" class="assets-storage-full">空间已满</span>
    </div>
    <ElAlert v-if="error && !uploadOpen" :title="error" type="error" :closable="false"
      ><ElButton text @click="load">重新加载</ElButton></ElAlert
    >
    <p v-if="loading && !data" class="assets-empty" role="status">正在读取你的素材…</p>
    <div v-else-if="!shown.length" class="assets-empty">
      <IconPhoto />
      <p>{{ query || filter ? '没有找到符合条件的素材' : '还没有保存素材' }}</p>
      <ElButton v-if="query || filter" @click="clearFilters">清除筛选</ElButton
      ><ElButton v-else :disabled="!uploadAvailable" @click="uploadOpen = true"
        >上传第一组图片</ElButton
      >
    </div>
    <div v-else class="assets-grid" :aria-busy="loading">
      <article v-for="asset in shown" :key="asset.id" class="asset-card">
        <button
          class="asset-image"
          type="button"
          :aria-label="`预览素材 ${asset.name}`"
          aria-haspopup="dialog"
          @click="preview = asset"
        >
          <img :src="asset.url" :alt="asset.name" loading="lazy" /><span>预览大图</span>
        </button>
        <div class="asset-info">
          <strong :title="asset.name">{{ asset.name }}</strong><span
            >{{ kindLabel(asset.kind) }} · {{ formatBytes(asset.size_bytes) }}</span
          >
        </div>
        <footer>
          <ElButton link class="list-action" :disabled="busy" @click="emit('select', asset)"
            >用作参考</ElButton
          ><ElButton
            link
            type="danger"
            class="list-action"
            :disabled="uploading"
            :aria-label="`删除素材 ${asset.name}`"
            @click="confirmDelete(asset)"
            >删除</ElButton
          >
        </footer>
      </article>
    </div>
    <StudioDialog
      v-model="uploadOpen"
      title="上传素材"
      width="720px"
      :before-close="beforeClose"
      :close-on-press-escape="!uploading"
      :show-close="!uploading"
      class="asset-upload-dialog"
      @closed="finishClose"
    >
      <div class="asset-upload-body">
        <p class="asset-upload-help">
          可一次选择多张图片，名称将自动填入。支持 PNG、JPEG、WebP，单张不超过 10 MB。
        </p>
        <div class="asset-upload-toolbar">
          <ElButton :disabled="uploading || !uploadAvailable" @click="fileInput?.click()"
            ><IconPhotoPlus />{{ queue.length ? '继续添加图片' : '选择图片' }}</ElButton
          ><StudioSelect
            id="batch-asset-kind"
            :model-value="kind"
            :options="[...assetKinds]"
            label="本批素材分类"
            :disabled="uploading"
            @update:model-value="kind = String($event) as AssetKind"
          />
        </div>
        <input
          ref="fileInput"
          class="file-input"
          type="file"
          multiple
          accept="image/png,image/jpeg,image/webp"
          aria-label="选择多张个人素材"
          @change="chooseFile"
        />
        <p v-if="!queue.length" class="asset-upload-placeholder">
          <IconPhoto />选择图片后，可逐张修改素材名称
        </p>
        <div v-for="item in queue" :key="item.id" class="asset-upload-row">
          <img v-if="item.preview" :src="item.preview" alt="待上传图片预览" /><IconPhoto
            v-else
            class="asset-upload-fallback"
          />
          <div class="asset-upload-field">
            <label :for="`asset-name-${item.id}`">素材名称</label
            ><ElInput
              :id="`asset-name-${item.id}`"
              v-model="item.name"
              maxlength="100"
              :disabled="uploading || item.status === 'done' || item.status === 'invalid'"
              :aria-invalid="!!item.error"
              :aria-describedby="`asset-status-${item.id}`"
            /><span
              :id="`asset-status-${item.id}`"
              :class="{ 'asset-upload-error': !!item.error }"
              >{{
                item.status === 'done'
                  ? '已保存'
                  : item.status === 'uploading'
                    ? '正在上传…'
                    : item.error || formatBytes(item.file.size)
              }}</span
            >
          </div>
          <ElButton
            link
            class="list-action"
            :disabled="uploading"
            :aria-label="`从上传列表移除 ${item.name}`"
            @click="removeQueued(item.id)"
            >移除</ElButton
          >
        </div>
      </div>
      <template #footer
        ><div class="asset-upload-footer">
          <span role="status"
            >{{ completed }} / {{ queue.length }} 张已保存{{ uploading ? ' · 正在上传' : '' }}</span
          ><ElButton :disabled="uploading" @click="uploadOpen = false">{{
            pending.length ? '稍后继续' : '完成'
          }}</ElButton
          ><ElButton
            type="primary"
            :loading="uploading"
            :disabled="loading || deleting || !pending.length || !uploadAvailable"
            @click="upload"
            >{{ completed ? '上传剩余' : '开始上传'
            }}{{ pending.length ? `（${pending.length}）` : '' }}</ElButton
          >
        </div></template
      >
    </StudioDialog>
    <ImageViewer
      :url="preview?.url || null"
      :urls="shown.map((asset) => asset.url)"
      :label="preview?.name"
      :download="preview?.url"
      @switch="(url) => (preview = shown.find((asset) => asset.url === url) || null)"
      @close="preview = null"
    />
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
  gap: 18px;
}
.assets-storage {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-top: -6px;
  color: var(--muted);
  font-size: 12px;
}
.assets-storage-full {
  color: var(--el-color-danger);
}
.assets-toolbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 150px auto auto;
  gap: 10px;
  align-items: center;
}
.assets-toolbar > .el-button {
  margin: 0;
}
.compact .assets-toolbar {
  grid-template-columns: minmax(0, 1fr) auto auto;
}
.compact .assets-toolbar > .el-input {
  grid-column: 1 / -1;
}
.assets-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 14px;
  min-height: 260px;
  color: var(--muted);
  font-size: 14px;
  text-align: center;
}
.assets-empty > svg {
  width: 36px;
  height: 36px;
}
.assets-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 18px;
}
.asset-card {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
}
.asset-image {
  position: relative;
  display: block;
  width: 100%;
  aspect-ratio: 4 / 3;
  padding: 12px;
  border: 0;
  border-bottom: 1px solid var(--line);
  cursor: zoom-in;
  background: #f3f5f5;
}
.asset-image img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.asset-image span {
  position: absolute;
  right: 8px;
  bottom: 8px;
  padding: 4px 7px;
  border-radius: 5px;
  background: #fffffff0;
  color: var(--muted);
  font-size: 11px;
}
.asset-info {
  display: grid;
  gap: 7px;
  padding: 14px 14px 8px;
}
.asset-info strong {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 14px;
  font-weight: 550;
}
.asset-info > span {
  color: var(--muted);
  font-size: 12px;
}
.asset-card footer {
  display: flex;
  justify-content: space-between;
  gap: 14px;
  padding: 0 14px 8px;
}
.asset-card footer .el-button {
  margin: 0;
}
.compact .assets-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.asset-upload-body {
  display: grid;
  gap: 16px;
  padding: 22px;
}
.asset-upload-help {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.8;
}
.asset-upload-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.asset-upload-toolbar > :last-child {
  max-width: 180px;
}
.asset-upload-placeholder {
  display: grid;
  place-items: center;
  gap: 12px;
  min-height: 150px;
  margin: 0;
  border: 1px dashed var(--line);
  border-radius: 10px;
  color: var(--muted);
  font-size: 13px;
  text-align: center;
}
.asset-upload-row {
  display: grid;
  grid-template-columns: 68px minmax(0, 1fr) auto;
  gap: 14px;
  align-items: center;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.asset-upload-row > img,
.asset-upload-fallback {
  width: 68px;
  height: 68px;
  padding: 4px;
  object-fit: contain;
  border-radius: 8px;
  background: #f3f5f5;
}
.asset-upload-field {
  display: grid;
  min-width: 0;
  gap: 6px;
}
.asset-upload-field label,
.asset-upload-field > span {
  color: var(--muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.asset-upload-field > .asset-upload-error {
  color: var(--el-color-danger);
}
.asset-upload-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
}
.asset-upload-footer > span {
  margin-right: auto;
  font-size: 12px;
  color: var(--muted);
}
@media (max-width: 1100px) {
  .assets-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 680px) {
  .assets-grid,
  .compact .assets-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
  .assets-toolbar {
    grid-template-columns: minmax(0, 1fr) auto auto;
  }
  .assets-toolbar > .el-input {
    grid-column: 1 / -1;
  }
  .asset-info {
    padding: 12px 10px 8px;
  }
  .asset-card footer {
    padding-inline: 10px;
  }
  .asset-upload-body {
    padding: 16px;
  }
  .asset-upload-toolbar {
    align-items: stretch;
    flex-wrap: wrap;
  }
  .asset-upload-row {
    grid-template-columns: 48px minmax(0, 1fr) auto;
    gap: 8px;
  }
  .asset-upload-row > img,
  .asset-upload-fallback {
    width: 48px;
    height: 48px;
  }
  .asset-upload-footer > span {
    width: 100%;
    text-align: left;
  }
}
</style>
