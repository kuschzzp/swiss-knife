<script setup lang="ts">
import { useErrorToast } from '../../../shared/useErrorToast'

/** 完整素材库的搜索、来源/题材筛选与分页；只按需加载当前页缩略图。 */
import { computed, nextTick, onUnmounted, ref, useId, watch } from 'vue'
import {
  IconSearch,
  IconChevronDown,
  IconChevronLeft,
  IconChevronRight,
  IconSearchOff,
} from '@tabler/icons-vue'
import { useLibraryCatalog } from '../useLibraryCatalog'
import type { ApplyMode, LibraryItem, TemplateValues } from '../types'
import { useStudio } from '../../../studio'
import CatalogCard from './CatalogCard.vue'
import TemplateDetail from './TemplateDetail.vue'
import TemplateDetailActions from './TemplateDetailActions.vue'
import LibraryDialog from './LibraryDialog.vue'
const props = withDefaults(
  defineProps<{ favorites?: boolean; compact?: boolean; busy?: boolean }>(),
  { favorites: false, compact: false, busy: false },
)
const emit = defineEmits<{
  apply: [item: LibraryItem, values: TemplateValues, mode: ApplyMode]
  failed: [cause: unknown]
}>()
const { draft } = useStudio()
// 两个素材入口复用此组件，筛选面板每次进入均收起；收起只改变展示，不清空条件。
const filtersOpen = ref(false)
const filtersId = `catalog-filters-${useId()}`
const filtersTrigger = ref<HTMLButtonElement>()
const searchInput = ref<HTMLInputElement>()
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
let timer: ReturnType<typeof setTimeout> | undefined
const categories = computed(() => result.value?.facets.categories || [])
const sources = computed(() => result.value?.facets.sources || [])
const activeFilters = computed(() => [search.value, category.value, source.value].filter(Boolean))
const filterSummary = computed(() => activeFilters.value.join(' · '))
async function toggleFilters() {
  filtersOpen.value = !filtersOpen.value
  if (filtersOpen.value) {
    await nextTick()
    searchInput.value?.focus()
  }
}
function closeFilters() {
  filtersOpen.value = false
  filtersTrigger.value?.focus()
}
function resetFilters() {
  clearTimeout(timer)
  query.value = ''
  search.value = ''
  category.value = ''
  source.value = ''
  page.value = 1
}
const sourceLabel = (name: string) =>
  name === 'Banana Prompt Quicker'
    ? 'Banana'
    : name.startsWith('GPT Image 2')
      ? 'GPT Image 2'
      : name
function refresh() {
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
  page.value = 1
}
function selectSource(value: string) {
  source.value = value
  page.value = 1
}
// 防抖与请求版本配合，用户快速输入或切换筛选时旧响应不能覆盖新列表。
watch(query, () => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    search.value = query.value.trim()
    page.value = 1
  }, 300)
})
watch([search, category, source, page, () => props.favorites], refresh, { immediate: true })
onUnmounted(() => clearTimeout(timer))
async function favorite(item: LibraryItem) {
  await toggleFavorite(item)
  if (props.favorites) refresh()
}
function apply(item: LibraryItem, values: TemplateValues, mode: ApplyMode) {
  emit('apply', item, values, mode)
  selected.value = null
}

useErrorToast(error)
</script>
<template>
  <section class="catalog-browser" :class="{ compact }">
    <div class="catalog-toolbar">
      <button
        ref="filtersTrigger"
        class="button secondary small catalog-filter-toggle"
        type="button"
        :aria-expanded="filtersOpen"
        :aria-controls="filtersId"
        @click="toggleFilters"
      >
        <IconSearch />搜索与筛选<span v-if="activeFilters.length" class="catalog-filter-count">{{
          activeFilters.length
        }}</span
        ><IconChevronDown :class="{ expanded: filtersOpen }" />
      </button>
      <span
        v-if="!filtersOpen && filterSummary"
        class="catalog-filter-summary"
        :title="filterSummary"
        >{{ filterSummary }}</span
      >
      <button
        v-if="activeFilters.length || query.trim()"
        class="text-button"
        type="button"
        @click="resetFilters"
      >
        重置
      </button>
      <span class="catalog-result-count">{{ result?.total ?? '—' }} 个案例</span>
    </div>
    <div
      :id="filtersId"
      v-show="filtersOpen"
      class="catalog-filters-panel"
      role="region"
      aria-label="素材搜索与筛选"
      @keydown.esc.prevent.stop="closeFilters"
    >
      <div class="catalog-search-row">
        <label class="catalog-search"
          ><IconSearch /><input
            ref="searchInput"
            v-model="query"
            type="search"
            placeholder="搜索画面、风格、作者或提示词…"
            aria-label="搜索灵感素材"
        /></label>
      </div>
      <div class="catalog-filter-stack">
        <div class="catalog-categories" role="group" aria-label="灵感分类">
          <span>题材</span
          ><button type="button" :aria-pressed="!category" @click="selectCategory('')">全部</button
          ><button
            v-for="item in categories"
            :key="item.name"
            type="button"
            :aria-pressed="category === item.name"
            @click="selectCategory(item.name)"
          >
            {{ item.name }}<small>{{ item.count }}</small>
          </button>
        </div>
        <div class="catalog-sources" role="group" aria-label="素材来源">
          <span>来源</span
          ><button type="button" :aria-pressed="!source" @click="selectSource('')">全部来源</button
          ><button
            v-for="item in sources"
            :key="item.name"
            type="button"
            :aria-pressed="source === item.name"
            @click="selectSource(item.name)"
          >
            {{ sourceLabel(item.name) }}<small>{{ item.count }}</small>
          </button>
        </div>
      </div>
    </div>
    <p v-if="error" class="feedback-actions">
      <button class="text-button" type="button" @click="refresh">重新加载</button>
    </p>
    <div v-if="loading" class="catalog-skeleton" role="status" aria-label="正在加载灵感">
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
    <div v-else class="catalog-grid">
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
    <nav
      v-if="result && result.total > result.page_size"
      class="catalog-pagination"
      aria-label="灵感分页"
    >
      <button
        class="button secondary small"
        type="button"
        :disabled="page <= 1 || loading"
        @click="page--"
      >
        <IconChevronLeft />上一页</button
      ><span>{{ page }} / {{ Math.ceil(result.total / result.page_size) }}</span
      ><button
        class="button secondary small"
        type="button"
        :disabled="!result.next_page || loading"
        @click="page++"
      >
        下一页<IconChevronRight />
      </button>
    </nav>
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
  gap: 24px;
  min-width: 0;
}
.catalog-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  min-width: 0;
}
.catalog-filter-toggle {
  flex: none;
  min-height: 38px;
  font-size: 13px;
  border-radius: 8px;
}
.catalog-filter-toggle > svg:last-child {
  width: 14px;
  height: 14px;
  transition: transform var(--motion-fast);
}
.catalog-filter-toggle > svg.expanded {
  transform: rotate(180deg);
}
.catalog-filter-count {
  display: inline-grid;
  place-items: center;
  min-width: 19px;
  height: 19px;
  padding: 0 5px;
  border-radius: 4px;
  background: #eaf0f0;
  color: #275565;
  font-size: 11px;
}
.catalog-filter-summary {
  flex: 1;
  min-width: 0;
  max-width: 360px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--muted);
  font-size: 13px;
}
.catalog-result-count {
  margin-left: auto;
  color: var(--muted);
  font-size: 12px;
  white-space: nowrap;
}
.catalog-filters-panel {
  display: grid;
  gap: 20px;
  min-width: 0;
  padding: 22px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
}
.catalog-search-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.catalog-search {
  display: flex;
  align-items: center;
  gap: 12px;
  width: min(100%, 640px);
  min-height: 44px;
  padding: 0 14px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #f7f8f8;
  color: var(--muted);
}
.catalog-search:focus-within {
  border-color: var(--focus-border);
  box-shadow: 0 0 0 3px #eaf0f0;
}
.catalog-search input {
  width: 100%;
  min-width: 0;
  padding: 12px 0;
  border: 0;
  outline: 0;
  background: none;
  color: var(--ink);
  font: inherit;
  font-size: 14px;
}
.catalog-search svg {
  flex: none;
  width: 18px;
}
.catalog-filter-stack {
  display: grid;
  gap: 14px;
}
.catalog-categories,
.catalog-sources {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.catalog-categories > span,
.catalog-sources > span {
  width: 42px;
  font-size: 12px;
  color: var(--muted);
}
.catalog-categories button,
.catalog-sources button {
  min-height: 34px;
  padding: 6px 11px;
  border: 1px solid transparent;
  border-radius: 7px;
  background: transparent;
  color: var(--muted);
  font-size: 13px;
}
.catalog-categories button:hover,
.catalog-sources button:hover {
  background: #f7f8f8;
}
.catalog-categories button[aria-pressed='true'],
.catalog-sources button[aria-pressed='true'] {
  color: #275565;
  background: #eaf0f0;
  border-color: #dbe5e5;
}
.catalog-categories small,
.catalog-sources small {
  margin-left: 6px;
  opacity: 0.7;
  font-size: 10px;
}
.catalog-grid {
  columns: 4 210px;
  column-gap: 22px;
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
.catalog-pagination {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 20px;
  font-size: 13px;
  color: var(--muted);
  margin-top: 4px;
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
  .catalog-grid,
  .compact .catalog-grid {
    columns: 2 140px;
    column-gap: 14px;
  }
  .catalog-skeleton {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
  }
  .catalog-search input {
    font-size: 16px;
  }
  .catalog-filter-summary {
    flex-basis: 100%;
    order: 1;
    max-width: 100%;
  }
  .catalog-categories > span,
  .catalog-sources > span {
    width: 100%;
    padding-bottom: 4px;
  }
  .catalog-categories button,
  .catalog-sources button {
    padding: 6px 9px;
    font-size: 12px;
  }
  .catalog-filters-panel {
    padding: 16px;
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
</style>
