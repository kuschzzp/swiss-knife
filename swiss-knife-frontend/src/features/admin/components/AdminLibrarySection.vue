<script setup lang="ts">
import { useErrorToast } from '../../../shared/useErrorToast'

/** 订阅来源与素材可见性共用一个管理入口，替代手动导入和审核流程。 */
import { computed, ref } from 'vue'
import { IconEye, IconEyeOff, IconSearch } from '@tabler/icons-vue'
import { useAdminLibrary } from '../library/useAdminLibrary'
import MaterialSourcesPanel from './MaterialSourcesPanel.vue'
import AdminMaterialDrawer from './AdminMaterialDrawer.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import type { AdminLibraryItem } from '../library/types'
const props = defineProps<{ refreshToken: number }>()
const emit = defineEmits<{ failed: [cause: unknown] }>()
const tab = ref<'items' | 'sources'>('items')
const selected = ref<AdminLibraryItem | null>(null)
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
    <div class="material-tabs" role="group" aria-label="素材管理视图">
      <button
        class="admin-button"
        type="button"
        :aria-pressed="tab === 'items'"
        @click="changeTab('items')"
      >
        素材内容
      </button>
      <button
        class="admin-button"
        type="button"
        :aria-pressed="tab === 'sources'"
        @click="changeTab('sources')"
      >
        订阅来源
      </button>
    </div>
    <MaterialSourcesPanel
      v-if="tab === 'sources'"
      :refresh-token="refreshToken"
      @failed="emit('failed', $event)"
    />
    <template v-else>
      <div class="admin-section-toolbar admin-library-toolbar">
        <label class="admin-library-search">
          <IconSearch aria-hidden="true" /><input
            v-model="query"
            type="search"
            aria-label="搜索素材标题、提示词或作者"
            placeholder="搜索标题、提示词或作者"
          />
        </label>
        <StudioSelect v-model="source" :options="sourceOptions" label="素材来源" />
        <StudioSelect
          v-model="status"
          :options="[
            { value: '', label: '全部状态' },
            { value: 'published', label: '展示中' },
            { value: 'hidden', label: '已隐藏' },
          ]"
          label="素材可见性"
        />
      </div>

      <div v-if="loading" class="admin-loading" role="status">正在读取素材…</div>
      <div v-else-if="!data?.items.length" class="admin-panel admin-empty">没有匹配的素材。</div>
      <div v-else class="admin-library-list">
        <article v-for="item in data.items" :key="item.id">
          <button
            class="material-preview"
            type="button"
            :aria-label="`查看${item.title}`"
            @click="selected = item"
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
          <div>
            <button class="material-title" type="button" @click="selected = item">
              {{ item.title }}
            </button>
            <p>{{ item.category }} · {{ item.source_name }} · {{ item.author || '未署名' }}</p>
            <span
              class="admin-badge"
              :data-state="item.status === 'published' ? 'succeeded' : 'failed'"
              >{{ item.status === 'published' ? '展示中' : '已隐藏' }}</span
            >
          </div>
          <button class="admin-button" type="button" :disabled="busy" @click="toggleStatus(item)">
            <component :is="item.status === 'published' ? IconEyeOff : IconEye" />{{
              item.status === 'published' ? '隐藏' : '恢复展示'
            }}
          </button>
        </article>
      </div>
      <nav
        v-if="data && data.total > data.page_size"
        class="admin-pagination"
        aria-label="素材管理分页"
      >
        <span>{{ data.total }} 条 · 第 {{ page }} 页</span
        ><button
          class="admin-button"
          type="button"
          :disabled="page <= 1 || loading"
          @click="page--"
        >
          上一页</button
        ><button
          class="admin-button"
          type="button"
          :disabled="!data.next_page || loading"
          @click="page++"
        >
          下一页
        </button>
      </nav>
    </template>

    <AdminMaterialDrawer
      v-if="selected"
      :item="selected"
      :busy="busy"
      @close="selected = null"
      @toggle="toggleStatus(selected)"
    />
  </section>
</template>
<style scoped>
/* 素材采用紧凑列表，封面帮助识别对象，状态和可见性操作始终可见。 */
.admin-library {
  display: grid;
  gap: 22px;
}
.material-tabs {
  display: flex;
  gap: 28px;
  border-bottom: 1px solid var(--admin-line);
}
.material-tabs .admin-button {
  min-height: 44px;
  padding: 6px 0 14px;
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  color: var(--admin-muted);
  background: transparent;
  font-size: 14px;
}
.material-tabs .admin-button[aria-pressed='true'] {
  border-bottom-color: var(--admin-ink);
  color: var(--admin-ink);
  font-weight: 600;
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
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1 1 320px;
  max-width: 460px;
  min-height: 40px;
  padding: 0 12px;
  border: 1px solid var(--admin-line);
  border-radius: 8px;
  background: #fff;
  color: var(--admin-muted);
}
.admin-library-search:focus-within {
  border-color: var(--admin-accent);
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
  cursor: pointer;
}
.material-preview img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.admin-library-list article > div {
  flex: 1;
  min-width: 0;
}
.material-title {
  display: -webkit-box;
  width: 100%;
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
  cursor: pointer;
}
.material-title:hover {
  color: var(--admin-accent);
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
    flex-wrap: wrap;
    gap: 14px;
    padding: 16px;
  }
  .admin-library-list article > .admin-button {
    margin-left: auto;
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
