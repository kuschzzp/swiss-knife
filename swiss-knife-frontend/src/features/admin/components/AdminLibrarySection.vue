<script setup lang="ts">
/** 订阅来源与素材可见性共用一个管理入口，替代手动导入和审核流程。 */
import { computed, ref } from 'vue'
import { IconSearch, IconEye, IconEyeOff } from '@tabler/icons-vue'
import { useAdminLibrary } from '../library/useAdminLibrary'
import MaterialSourcesPanel from './MaterialSourcesPanel.vue'
import LibraryDialog from '../../library/components/LibraryDialog.vue'
import TemplateDetail from '../../library/components/TemplateDetail.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import type { AdminLibraryItem } from '../library/types'
const props = defineProps<{ refreshToken: number }>()
const emit = defineEmits<{ failed: [cause: unknown] }>()
const tab = ref<'items' | 'sources'>('items')
const selected = ref<AdminLibraryItem | null>(null)
const { data, loading, busy, error, query, status, source, page, search, toggleStatus, load } =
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
</script>
<template>
  <section class="admin-library">
    <div class="material-tabs" role="group" aria-label="素材管理视图">
      <button
        class="admin-button"
        :class="{ 'admin-button-primary': tab === 'items' }"
        type="button"
        :aria-pressed="tab === 'items'"
        @click="changeTab('items')"
      >
        素材内容
      </button>
      <button
        class="admin-button"
        :class="{ 'admin-button-primary': tab === 'sources' }"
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
      <div class="admin-section-toolbar">
        <form class="admin-search" @submit.prevent="search">
          <IconSearch /><input
            v-model="query"
            aria-label="搜索素材管理"
            placeholder="搜索标题、提示词或作者"
          /><button class="admin-channel-toggle" type="submit">搜索</button>
        </form>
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
      <p v-if="error" class="admin-feedback admin-feedback-error" role="alert">{{ error }}</p>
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
    <LibraryDialog v-if="selected" :title="selected.title" wide @close="selected = null"
      ><TemplateDetail :item="selected"
    /></LibraryDialog>
  </section>
</template>
<style scoped>
.admin-library {
  display: grid;
  gap: 20px;
}
.material-tabs {
  display: flex;
  gap: 8px;
}
.admin-library-list {
  display: grid;
  gap: 12px;
}
.admin-library-list article {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fff;
}
.material-preview {
  display: grid;
  place-items: center;
  width: 96px;
  height: 76px;
  overflow: hidden;
  background: var(--panel);
  border: 0;
  border-radius: 9px;
  flex: none;
  color: var(--muted);
  font-size: 12px;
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
  display: block;
  padding: 0;
  background: none;
  border: 0;
  font: inherit;
  font-size: 14px;
  text-align: left;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.material-title:hover {
  color: var(--blue);
}
.admin-library-list p {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
  margin: 6px 0;
}
@media (max-width: 620px) {
  .admin-library-list article {
    flex-wrap: wrap;
  }
  .admin-library-list article > .admin-button {
    margin-left: auto;
  }
  .material-preview {
    width: 70px;
    height: 70px;
  }
}
</style>
