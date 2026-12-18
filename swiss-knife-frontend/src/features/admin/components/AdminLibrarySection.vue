<script setup lang="ts">
import { useErrorToast } from '../../../shared/useErrorToast'

/** 订阅来源与素材可见性共用一个管理入口，替代手动导入和审核流程。 */
import { computed, ref } from 'vue'
import { IconSearch } from '@tabler/icons-vue'
import { useAdminLibrary } from '../library/useAdminLibrary'
import MaterialSourcesPanel from './MaterialSourcesPanel.vue'
import AdminMaterialDrawer from './AdminMaterialDrawer.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import ImageViewer from '../../../components/ImageViewer.vue'
import type { AdminLibraryItem } from '../library/types'
const props = defineProps<{ refreshToken: number }>()
const emit = defineEmits<{ failed: [cause: unknown] }>()
const tab = ref<'items' | 'sources'>('items')
const selected = ref<AdminLibraryItem | null>(null)
const preview = ref<AdminLibraryItem | null>(null)
const { data, loading, busy, error, query, status, source, page, toggleStatus, load } =
  useAdminLibrary(
    () => props.refreshToken,
    (cause) => emit('failed', cause),
  )
const sourceOptions = computed(() => [
  { value: '', label: '全部来源' },
  ...(data.value?.facets.sources ?? []).map((row) => ({ value: row.name, label: row.name })),
])
function changeTab(value: 'items' | 'sources') {
  tab.value = value
  if (value === 'items') void load()
}

useErrorToast(error)
</script>
<template>
  <section class="admin-library">
    <ElSegmented
      v-model="tab"
      :options="[
        { label: '素材内容', value: 'items' },
        { label: '订阅来源', value: 'sources' },
      ]"
      aria-label="素材管理视图"
      @change="changeTab(tab)"
    />
    <MaterialSourcesPanel
      v-if="tab === 'sources'"
      :refresh-token="refreshToken"
      @failed="emit('failed', $event)"
    />
    <template v-else>
      <div class="admin-section-toolbar admin-library-toolbar">
        <ElInput
          class="admin-library-search"
          :prefix-icon="IconSearch"
          clearable
          v-model="query"
          type="search"
          aria-label="搜索素材标题、提示词或作者"
          placeholder="搜索标题、提示词或作者"
        />
        <StudioSelect
          v-model="source"
          :options="sourceOptions"
          label="素材来源"
          placeholder="全部来源"
        />
        <StudioSelect
          v-model="status"
          :options="[
            { value: '', label: '全部状态' },
            { value: 'published', label: '展示中' },
            { value: 'hidden', label: '已隐藏' },
          ]"
          label="素材可见性"
          placeholder="全部状态"
        />
      </div>

      <div v-if="loading" class="admin-loading" role="status">正在读取素材…</div>
      <ElEmpty v-else-if="!data?.items.length" description="没有匹配的素材。" />
      <div v-else class="admin-library-list">
        <article v-for="item in data.items" :key="item.id">
          <button
            type="button"
            class="material-preview"
            :disabled="!item.cover_url"
            :aria-label="item.cover_url ? `放大查看 ${item.title}` : `${item.title} 暂无预览图`"
            aria-haspopup="dialog"
            @click="preview = item"
          >
            <img
              v-if="item.cover_url"
              :src="item.cover_url"
              alt=""
              loading="lazy"
              referrerpolicy="no-referrer"
              @error="($event.target as HTMLImageElement).hidden = true"
            /><span v-else>无预览</span>
          </button>
          <div class="material-summary">
            <h3 class="material-title">{{ item.title }}</h3>
            <p>{{ item.category }} · {{ item.source_name }} · {{ item.author || '未署名' }}</p>
            <span
              class="admin-badge"
              :data-state="item.status === 'published' ? 'succeeded' : 'failed'"
              >{{ item.status === 'published' ? '展示中' : '已隐藏' }}</span
            >
          </div>
          <div class="material-actions">
            <ElButton
              link
              class="list-action"
              :aria-label="`查看素材详情 ${item.title}`"
              @click="selected = item"
              >详情</ElButton
            >
            <ElButton link class="list-action" :disabled="busy" @click="toggleStatus(item)">
              {{ item.status === 'published' ? '隐藏' : '恢复展示' }}
            </ElButton>
          </div>
        </article>
      </div>
      <nav
        v-if="data && data.total > data.page_size"
        class="admin-pagination"
        aria-label="素材管理分页"
      >
        <ElPagination
          v-model:current-page="page"
          :page-size="data.page_size"
          :total="data.total"
          :disabled="loading"
          layout="total, prev, pager, next"
          :pager-count="5"
          background
        />
      </nav>
    </template>

    <AdminMaterialDrawer
      v-if="selected"
      :item="selected"
      :busy="busy"
      @close="selected = null"
      @toggle="toggleStatus(selected)"
    />
    <ImageViewer
      :url="preview?.cover_url || null"
      :label="preview?.title"
      open-in-new-tab
      @close="preview = null"
    />
  </section>
</template>
<style scoped>
/* 素材采用紧凑列表，封面帮助识别对象，状态和可见性操作始终可见。 */
.admin-library {
  display: grid;
  gap: 22px;
}
.admin-library > .el-segmented {
  justify-self: start;
}
/* 搜索与筛选收拢为一组：输入即检索，不再单独放搜索按钮。 */
.admin-library-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-start;
  gap: 10px;
  margin-bottom: 0;
}
.admin-library-search {
  flex: 1 1 320px;
  max-width: 460px;
}
.admin-library-search:focus-within {
  color: var(--admin-accent);
}
.admin-library-search input {
  flex: 1;
  min-width: 0;
  padding: 10px 0;
  border: 0;
  outline: 0;
  background: none;
  color: var(--admin-ink);
  font: inherit;
  font-size: 13px;
}
.admin-library-toolbar > .studio-select {
  flex: none;
  width: 200px;
}
.admin-library-list {
  display: grid;
  overflow: hidden;
  border: 1px solid var(--admin-line);
  border-radius: 10px;
  background: #fff;
}
.admin-library-list article {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 18px 20px;
}
.admin-library-list article + article {
  border-top: 1px solid var(--admin-line);
}
.material-preview {
  display: grid;
  place-items: center;
  flex: none;
  width: 88px;
  height: 76px;
  padding: 0;
  overflow: hidden;
  border: 0;
  border-radius: 6px;
  color: var(--admin-muted);
  background: #f0f4f4;
  font-size: 12px;
  cursor: zoom-in;
}
.material-preview:disabled {
  cursor: default;
}
.material-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.material-summary {
  flex: 1;
  min-width: 0;
}
.material-title {
  display: -webkit-box;
  width: 100%;
  margin: 0;
  padding: 0;
  overflow: hidden;
  border: 0;
  color: var(--admin-ink);
  background: none;
  font: inherit;
  font-size: 15px;
  font-weight: 500;
  text-align: left;
  overflow-wrap: anywhere;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
.material-actions {
  display: flex;
  flex: none;
  align-items: center;
  gap: 14px;
}
.material-actions > .el-button {
  margin: 0;
}
.admin-library-list p {
  margin: 6px 0 8px;
  overflow: hidden;
  color: var(--admin-muted);
  font-size: 12px;
  line-height: 1.7;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 620px) {
  .admin-library-list article {
    display: grid;
    grid-template-columns: 64px minmax(0, 1fr);
    gap: 12px;
    padding: 16px;
  }
  .material-actions {
    grid-column: 2;
  }
  .material-preview {
    width: 64px;
    height: 64px;
  }
  .admin-library-toolbar > .studio-select {
    flex: 1;
    min-width: 130px;
  }
}
</style>
