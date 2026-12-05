<script setup lang="ts">
import { useErrorToast } from '../../../shared/useErrorToast'
import { toastSuccess } from '../../../shared/toasts'

/** 完整素材库的搜索、来源/题材筛选与滚动加载；只按需加载可视范围内的缩略图。 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch, watchEffect } from 'vue'
import { IconSearch, IconSearchOff, IconLoader2 } from '@tabler/icons-vue'
import { useLibraryCatalog } from '../useLibraryCatalog'
import type { ApplyMode, LibraryItem, TemplateValues } from '../types'
import { useStudio } from '../../../studio'
import CatalogCard from './CatalogCard.vue'
import TemplateDetail from './TemplateDetail.vue'
import TemplateDetailActions from './TemplateDetailActions.vue'
import LibraryDialog from './LibraryDialog.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
const props = withDefaults(
  defineProps<{ favorites?: boolean; compact?: boolean; busy?: boolean }>(),
  { favorites: false, compact: false, busy: false },
)
const emit = defineEmits<{
  apply: [item: LibraryItem, values: TemplateValues, mode: ApplyMode]
  failed: [cause: unknown]
}>()
const { draft } = useStudio()
const detail = ref<InstanceType<typeof TemplateDetail> | null>(null)
const { result, loading, error, favoriteBusy, load, toggleFavorite } = useLibraryCatalog((cause) =>
  emit('failed', cause),
)
const query = ref(''),
  search = ref(''),
  category = ref(''),
  source = ref(''),
  page = ref(1),
  selected = ref<LibraryItem | null>(null)
/** 追加加载中不显示整页骨架，保持已加载列表稳定。 */
const appending = ref(false)
const sentinel = ref<HTMLElement>()
let timer: ReturnType<typeof setTimeout> | undefined
let observer: IntersectionObserver | undefined
let retryAppend = false
const categories = computed(() => result.value?.facets.categories || [])
const sources = computed(() => result.value?.facets.sources || [])
const activeFilters = computed(() => [search.value, category.value, source.value].filter(Boolean))
function resetFilters() {
  clearTimeout(timer)
  query.value = ''
  search.value = ''
  category.value = ''
  source.value = ''
}
const sourceLabel = (name: string) =>
  name === 'Banana Prompt Quicker'
    ? 'Banana'
    : name.startsWith('GPT Image 2')
      ? 'GPT Image 2'
      : name
function refresh() {
  retryAppend = false
  void load({
    q: search.value,
    category: category.value,
    source: source.value,
    page: page.value,
    favorites: props.favorites,
  })
}
function selectCategory(value: string) {
  category.value = value
}
function selectSource(value: string) {
  source.value = value
}
// 防抖与请求版本配合，用户快速输入或切换筛选时旧响应不能覆盖新列表。
watch(query, () => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    search.value = query.value.trim()
  }, 300)
})
watch(
  [search, category, source, () => props.favorites],
  () => {
    page.value = 1
    refresh()
  },
  { immediate: true },
)
/** 滚动到底部时按需追加下一页；请求完成后若哨兵仍在视口内（内容不足一屏）继续补足。 */
async function loadMore() {
  const next = result.value?.next_page
  if (!next || loading.value) return
  retryAppend = true
  page.value = next
  appending.value = true
  try {
    await load(
      {
        q: search.value,
        category: category.value,
        source: source.value,
        page: next,
        favorites: props.favorites,
      },
      true,
    )
    await nextTick()
    const element = sentinel.value
    if (element?.isConnected && element.getBoundingClientRect().top < window.innerHeight + 600) {
      void loadMore()
    }
  } finally {
    appending.value = false
  }
}
function retryLoad() {
  if (retryAppend) void loadMore()
  else refresh()
}
onMounted(() => {
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) void loadMore()
    },
    { rootMargin: '600px 0px' },
  )
  watchEffect(() => {
    const element = sentinel.value
    if (!element || !observer) return
    observer.disconnect()
    observer.observe(element)
  })
})
onUnmounted(() => {
  clearTimeout(timer)
  observer?.disconnect()
})
/** 收藏视图取消收藏后本地移除，避免整列表重置回第一页。 */
async function favorite(item: LibraryItem) {
  const isFavorite = await toggleFavorite(item)
  if (isFavorite === undefined) return
  toastSuccess(isFavorite ? '已添加到我的收藏。' : '已取消收藏。')
  if (props.favorites && !isFavorite && result.value) {
    result.value = {
      ...result.value,
      items: result.value.items.filter((row) => row.id !== item.id),
      total: Math.max(0, result.value.total - 1),
    }
  }
}
function apply(item: LibraryItem, values: TemplateValues, mode: ApplyMode) {
  emit('apply', item, values, mode)
  selected.value = null
}

useErrorToast(error)
</script>
<template>
  <section class="catalog-browser" :class="{ compact, favorites }">
    <div class="catalog-toolbar">
      <ElInput
        class="catalog-search-field"
        :prefix-icon="IconSearch"
        clearable
        v-model="query"
        type="search"
        placeholder="搜索画面、风格、作者或提示词…"
        aria-label="搜索灵感素材"
      />
      <StudioSelect
        v-if="!favorites"
        class="catalog-filter-select"
        :model-value="category"
        :options="[
          { value: '', label: '全部题材' },
          ...categories.map((item) => ({
            value: item.name,
            label: `${item.name} · ${item.count}`,
          })),
        ]"
        label="灵感题材"
        @update:model-value="selectCategory(String($event))"
      />
      <StudioSelect
        v-if="!favorites"
        class="catalog-filter-select"
        :model-value="source"
        :options="[
          { value: '', label: '全部来源' },
          ...sources.map((item) => ({
            value: item.name,
            label: `${sourceLabel(item.name)} · ${item.count}`,
          })),
        ]"
        label="素材来源"
        @update:model-value="selectSource(String($event))"
      />
      <ElButton
        link
        v-if="activeFilters.length || query.trim()"
        class="studio-action text-button"
        @click="resetFilters"
      >
        重置
      </ElButton>
      <span class="catalog-result-count">{{ result?.total ?? '—' }} 个案例</span>
    </div>
    <p v-if="error" class="feedback-actions">
      <ElButton link class="studio-action text-button" @click="retryLoad">重新加载</ElButton>
    </p>
    <div
      v-if="loading && !appending"
      class="catalog-skeleton"
      role="status"
      aria-label="正在加载灵感"
    >
      <div v-for="n in 8" :key="n"></div>
    </div>
    <div v-else-if="!result?.items.length" class="catalog-empty">
      <IconSearchOff />
      <h3>{{ favorites ? '收藏你想再用的案例' : '没有找到对应案例' }}</h3>
      <p>
        {{
          favorites
            ? '点击卡片上的书签，喜欢的创作方向会保存在这里。'
            : '换个关键词，或清空题材、来源筛选再试试。'
        }}
      </p>
    </div>
    <template v-else>
      <div class="catalog-grid">
        <CatalogCard
          v-for="(item, index) in result.items"
          :key="item.id"
          :item="item"
          :eager="index < 8"
          :busy="favoriteBusy.has(item.id)"
          @open="selected = item"
          @favorite="favorite(item)"
        />
      </div>
      <div v-if="result?.next_page" ref="sentinel" class="catalog-sentinel">
        <span v-if="appending" class="catalog-sentinel-loading" role="status">
          <IconLoader2 aria-hidden="true" />正在加载更多…
        </span>
      </div>
      <p
        v-else-if="result && result.items.length > result.page_size"
        class="catalog-end"
        aria-live="polite"
      >
        已展示全部 {{ result.total }} 个案例
      </p>
    </template>
    <LibraryDialog
      v-if="selected"
      :title="selected.title"
      :busy="busy"
      wide
      @close="selected = null"
      ><TemplateDetail ref="detail" :item="selected" :busy="busy" @apply="apply" />
      <template #footer>
        <TemplateDetailActions
          :overwrites="!!draft.prompt.trim()"
          :busy="busy"
          @apply="detail?.apply($event)"
        />
      </template>
    </LibraryDialog>
  </section>
</template>
<style scoped>
.catalog-browser {
  display: grid;
  gap: 20px;
  min-width: 0;
}
.catalog-search-field {
  flex: 1 1 260px;
  min-width: 180px;
}
.catalog-filter-select {
  width: 200px;
  flex: 0 1 200px;
}
@media (max-width: 600px) {
  .catalog-search-field {
    flex-basis: 100%;
  }
  .catalog-filter-select {
    flex: 1 1 140px;
    width: auto;
  }
}
.catalog-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  min-width: 0;
}
.catalog-result-count {
  margin-left: auto;
  color: var(--muted);
  font-size: 12px;
  white-space: nowrap;
}
.catalog-grid {
  columns: 4 210px;
  column-gap: 22px;
}
/* 收藏卡片保持源数据顺序，使用行优先网格便于横向浏览。 */
.favorites .catalog-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 210px), 1fr));
  gap: 22px;
}
.favorites .catalog-grid :deep(.library-card) {
  display: block;
  margin-bottom: 0;
}
.catalog-skeleton {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 22px;
}
.catalog-skeleton > div {
  height: 320px;
  border-radius: 10px;
  background: #edf0f0;
}
.catalog-skeleton > div:nth-child(even) {
  height: 270px;
}
.catalog-sentinel {
  display: grid;
  place-items: center;
  min-height: 56px;
}
.catalog-sentinel-loading {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--muted);
  font-size: 13px;
}
.catalog-sentinel-loading svg {
  width: 15px;
  height: 15px;
  animation: catalog-spin 0.9s linear infinite;
}
@keyframes catalog-spin {
  to {
    transform: rotate(360deg);
  }
}
.catalog-end {
  margin: 0;
  padding: 8px 0 2px;
  color: var(--muted);
  font-size: 12px;
  text-align: center;
}
.catalog-empty {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 14px;
  min-height: 340px;
  padding: 32px;
  text-align: center;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  color: var(--muted);
}
.catalog-empty > svg {
  width: 32px;
  height: 32px;
  color: #889b9f;
  stroke-width: 1.4;
}
.catalog-empty h3 {
  font-size: 18px;
  color: var(--ink);
  font-weight: 550;
}
.catalog-empty p {
  max-width: 390px;
  font-size: 14px;
  line-height: 1.8;
}
.compact .catalog-grid {
  columns: 3 200px;
}
@media (max-width: 720px) {
  .catalog-browser {
    gap: 16px;
  }
  .catalog-grid,
  .compact .catalog-grid {
    columns: 2 140px;
    column-gap: 14px;
  }
  .favorites .catalog-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }
  .catalog-skeleton {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }
  .catalog-empty {
    min-height: 280px;
    padding: 24px;
  }
}
@media (max-width: 370px) {
  .catalog-grid,
  .compact .catalog-grid {
    columns: 1;
  }
}
@media (prefers-reduced-motion: reduce) {
  .catalog-sentinel-loading svg {
    animation: none;
  }
}
</style>
