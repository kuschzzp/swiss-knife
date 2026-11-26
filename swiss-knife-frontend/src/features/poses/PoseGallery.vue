<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import {
  IconChevronLeft,
  IconChevronRight,
  IconPhotoScan,
  IconPlus,
  IconSearch,
} from '@tabler/icons-vue'
import StudioSelect from '../../components/StudioSelect.vue'
import { useErrorToast } from '../../shared/useErrorToast'
import { toastInfo } from '../../shared/toasts'
import DeleteConfirmation from '../library/components/DeleteConfirmation.vue'
import PoseGalleryCard from './PoseGalleryCard.vue'
import type { GalleryCardView } from './PoseGalleryCard.vue'
import {
  matchesCatalogQuery,
  sceneCatalog,
  sceneCatalogViews,
  sceneForCatalogEntry,
} from './sceneCatalog'
import { editableScene } from './service'
import type { PersonalPose } from './service'
import type { ScenePoseDocument } from './sceneTypes'

const props = defineProps<{
  personal: PersonalPose[]
  loading: boolean
  error: string
  loggedIn: boolean
  busy?: boolean
  compact?: boolean
  allowApply?: boolean
  deletePose?: (id: string) => Promise<boolean>
}>()
const emit = defineEmits<{
  create: []
  photo: []
  edit: [asset: PersonalPose, scene?: ScenePoseDocument]
  copy: [scene: ScenePoseDocument]
  use: [value: ScenePoseDocument | PersonalPose]
  apply: [scene: ScenePoseDocument]
  reload: []
  login: []
}>()

const section = defineModel<'presets' | 'personal'>('section', { default: 'presets' })
const query = ref('')
const kind = ref<string | number>('')
const category = ref<string | number>('')
const framing = ref<string | number>('')
const grid = ref<HTMLElement>()
const personalTab = ref<HTMLButtonElement>()
const selectedDelete = ref<PersonalPose>()
const deleting = ref(false)
const deleteError = ref('')
const pages = reactive({ presets: 1, personal: 1 })
const pageSize = 12
const frameLabels = { full: '全身', upper: '半身' }
const categories = [...new Set(sceneCatalog.map((entry) => entry.category))]
const countOptions = [
  { value: '', label: '所有人数' },
  { value: 'single', label: '单人' },
  { value: 'group', label: '多人' },
]
const categoryOptions = [
  { value: '', label: '所有动作' },
  ...categories.map((value) => ({ value, label: value })),
]
const frameOptions = [
  { value: '', label: '所有取景' },
  ...Object.entries(frameLabels).map(([value, label]) => ({ value, label })),
]
const cards = sceneCatalog.map((entry) => ({
  entry,
  views: sceneCatalogViews.map(({ id, label }) => ({
    id,
    label,
    scene: sceneForCatalogEntry(entry, id),
  })),
  defaultView: entry.state.views.find((view) => view.camera === entry.state.camera)?.id ?? 'front',
  badges: [entry.kind === 'single' ? '单人' : '双人', frameLabels[entry.framing], entry.category],
}))
const visibleCards = computed(() =>
  cards.filter(
    ({ entry }) =>
      (!kind.value || kind.value === entry.kind) &&
      (!category.value || category.value === entry.category) &&
      (!framing.value || framing.value === entry.framing) &&
      matchesCatalogQuery(entry, query.value),
  ),
)
const personalCards = computed(() =>
  props.personal
    .filter(
      ({ pose_document }) => pose_document?.version !== 2 || pose_document.asset?.kind !== 'hand',
    )
    .map((asset) => {
      const scene = editableScene(asset) ?? undefined
      const views: GalleryCardView[] =
        scene?.views.map((view) => ({
          id: view.id,
          label: view.name,
          scene: { ...scene, camera: view.camera, ratio: view.ratio },
        })) ?? []
      const assetLabel =
        scene?.asset?.kind === 'figure'
          ? '单人姿势'
          : scene && scene.figures.length > 1
            ? `${scene.figures.length} 人场景`
            : '我的姿势'
      return {
        asset,
        scene,
        views,
        badges: [assetLabel],
        description: scene ? '可编辑人物、关节与镜头。' : '可从参考图提取人物姿势后编辑。',
      }
    }),
)
const hasFilters = computed(() =>
  Boolean(query.value.trim() || kind.value || category.value || framing.value),
)
const pageCount = computed(() => {
  const count = section.value === 'presets' ? visibleCards.value.length : personalCards.value.length
  return Math.max(1, Math.ceil(count / pageSize))
})
const currentPage = computed(() => Math.min(pages[section.value], pageCount.value))
const pageStart = computed(() => (currentPage.value - 1) * pageSize)
const presetPage = computed(() =>
  visibleCards.value.slice(pageStart.value, pageStart.value + pageSize),
)
const personalPage = computed(() =>
  personalCards.value.slice(pageStart.value, pageStart.value + pageSize),
)

watch([query, kind, category, framing], () => {
  pages.presets = 1
})
watch(
  [() => personalCards.value.length, () => props.loading, () => props.error],
  ([count, loading, error]) => {
    if (!loading && !error)
      pages.personal = Math.min(pages.personal, Math.max(1, Math.ceil(count / pageSize)))
  },
)
watch(
  () => props.personal,
  (poses) => {
    const selectedId = selectedDelete.value?.id
    if (selectedId && !poses.some(({ id }) => id === selectedId)) selectedDelete.value = undefined
  },
)

async function changePage(page: number) {
  if (props.busy || page < 1 || page > pageCount.value || page === currentPage.value) return
  pages[section.value] = page
  await nextTick()
  grid.value?.focus({ preventScroll: true })
  grid.value?.scrollIntoView({ block: 'start' })
}

function resetFilters() {
  query.value = ''
  kind.value = ''
  category.value = ''
  framing.value = ''
}

function applyLabel(scene?: ScenePoseDocument) {
  if (!props.allowApply || !scene) return undefined
  return scene.figures.length === 1 ? '套用动作' : '加入场景'
}

function requestDelete(asset: PersonalPose) {
  deleteError.value = ''
  selectedDelete.value = asset
}

async function confirmDelete() {
  const asset = selectedDelete.value
  if (!asset || !props.deletePose || deleting.value) return
  deleting.value = true
  deleteError.value = ''
  try {
    const removed = await props.deletePose(asset.id)
    selectedDelete.value = undefined
    if (!removed) return
    toastInfo('已删除姿势。')
    await nextTick()
    const focusTarget = grid.value ?? personalTab.value
    focusTarget?.focus({ preventScroll: true })
  } catch (cause) {
    deleteError.value = cause instanceof Error ? cause.message : '姿势删除失败，请重试。'
  } finally {
    deleting.value = false
  }
}

useErrorToast(() => props.error)
</script>

<template>
  <div class="pose-gallery" :class="{ 'pose-gallery-compact': compact }">
    <header class="pose-gallery-heading">
      <h1 v-if="!compact">姿势参考</h1>
      <div class="pose-gallery-heading-actions">
        <button class="button secondary" type="button" :disabled="busy" @click="emit('photo')">
          <IconPhotoScan aria-hidden="true" />从图片提取
        </button>
        <button class="button primary" type="button" :disabled="busy" @click="emit('create')">
          <IconPlus aria-hidden="true" />新增姿势
        </button>
      </div>
    </header>

    <div class="pose-gallery-tabs" role="group" aria-label="姿势图库范围">
      <button type="button" :aria-pressed="section === 'presets'" @click="section = 'presets'">
        预设姿势 <span>{{ cards.length }}</span>
      </button>
      <button
        ref="personalTab"
        type="button"
        :aria-pressed="section === 'personal'"
        @click="section = 'personal'"
      >
        我的姿势 <span>{{ personalCards.length }}</span>
      </button>
    </div>

    <template v-if="section === 'presets'">
      <div class="pose-gallery-filter-bar" role="search" aria-label="筛选预设姿势">
        <label class="pose-gallery-search">
          <IconSearch aria-hidden="true" />
          <input
            v-model="query"
            type="search"
            aria-label="搜索预设姿势"
            placeholder="搜索剪刀手、牵手、单脚站立…"
          />
        </label>
        <div class="pose-gallery-filters">
          <StudioSelect v-model="kind" :options="countOptions" label="按人数筛选" />
          <StudioSelect v-model="category" :options="categoryOptions" label="按动作分类筛选" />
          <StudioSelect v-model="framing" :options="frameOptions" label="按取景范围筛选" />
        </div>
        <div class="pose-gallery-result">
          <span role="status">{{ visibleCards.length }} 个姿势</span>
          <button v-if="hasFilters" class="text-button" type="button" @click="resetFilters">
            清除筛选
          </button>
        </div>
      </div>
      <div
        v-if="presetPage.length"
        ref="grid"
        class="pose-gallery-grid"
        tabindex="-1"
        role="group"
        :aria-label="`预设姿势，第 ${currentPage} 页`"
      >
        <PoseGalleryCard
          v-for="{ entry, views, defaultView, badges } in presetPage"
          :key="entry.id"
          :name="entry.name"
          :description="entry.description"
          :badges="badges"
          :scene="entry.state"
          :views="views"
          :default-view="defaultView"
          :busy="busy"
          :apply-label="applyLabel(entry.state)"
          @copy="emit('copy', $event)"
          @apply="emit('apply', $event)"
          @use="emit('use', $event ?? entry.state)"
        />
      </div>
      <div v-else class="pose-gallery-empty">
        <h2>没有符合条件的姿势</h2>
        <p>可以换个关键词，或清除筛选查看全部预设。</p>
        <button class="button secondary" type="button" @click="resetFilters">清除筛选</button>
      </div>
    </template>

    <div v-else-if="!loggedIn" class="pose-gallery-empty">
      <h2>保存你的专属动作</h2>
      <p>登录后，创建和保存的姿势会出现在这里。</p>
      <button class="button primary" type="button" @click="emit('login')">登录账号</button>
    </div>
    <div v-else-if="loading" class="pose-gallery-empty" role="status">
      <span class="spinner"></span>
      <p>正在加载我的姿势…</p>
    </div>
    <div v-else-if="error" class="pose-gallery-empty">
      <h2>暂时无法加载我的姿势</h2>
      <button class="button secondary" type="button" @click="emit('reload')">重新加载</button>
    </div>
    <div v-else-if="!personalCards.length" class="pose-gallery-empty">
      <h2>还没有自己的姿势</h2>
      <p>试试从图片提取，或者编辑一个预设并保存。</p>
      <button class="button secondary" type="button" @click="emit('photo')">
        <IconPhotoScan aria-hidden="true" />从图片提取
      </button>
    </div>
    <div
      v-else
      ref="grid"
      class="pose-gallery-grid"
      tabindex="-1"
      role="group"
      :aria-label="`我的姿势，第 ${currentPage} 页`"
    >
      <PoseGalleryCard
        v-for="{ asset, scene, views, badges, description } in personalPage"
        :key="asset.id + asset.url"
        :name="asset.name"
        :description="description"
        :badges="badges"
        :scene="scene"
        :thumbnail="asset.url"
        :views="views"
        :busy="busy || deleting"
        :deletable="Boolean(deletePose)"
        editable
        :apply-label="applyLabel(scene)"
        @edit="emit('edit', asset, $event)"
        @copy="emit('copy', $event)"
        @apply="emit('apply', $event)"
        @delete="requestDelete(asset)"
        @use="emit('use', $event ?? asset)"
      />
    </div>
    <DeleteConfirmation
      v-if="selectedDelete"
      :name="selectedDelete.name"
      description="将从「我的姿势」删除这项素材。引用它的配方会提示重新选择参考图。"
      :busy="deleting"
      :error="deleteError"
      @close="selectedDelete = undefined"
      @confirm="confirmDelete"
    />
    <nav
      v-if="pageCount > 1 && (section === 'presets' || (loggedIn && !loading && !error))"
      class="pose-gallery-pagination"
      aria-label="姿势图库分页"
    >
      <button
        class="button secondary"
        type="button"
        :disabled="busy || currentPage === 1"
        aria-label="上一页"
        @click="changePage(currentPage - 1)"
      >
        <IconChevronLeft aria-hidden="true" />
      </button>
      <button
        v-for="page in pageCount"
        :key="page"
        class="button secondary pose-gallery-page"
        type="button"
        :aria-current="page === currentPage ? 'page' : undefined"
        :aria-label="`第 ${page} 页`"
        :disabled="busy"
        @click="changePage(page)"
      >
        {{ page }}
      </button>
      <button
        class="button secondary"
        type="button"
        :disabled="busy || currentPage === pageCount"
        aria-label="下一页"
        @click="changePage(currentPage + 1)"
      >
        <IconChevronRight aria-hidden="true" />
      </button>
    </nav>
  </div>
</template>

<style scoped>
.pose-gallery {
  display: grid;
  align-content: start;
  gap: 22px;
  min-width: 0;
  width: 100%;
}
.pose-gallery-compact {
  gap: 15px;
}
.pose-gallery-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.pose-gallery-compact .pose-gallery-heading {
  justify-content: flex-end;
}
.pose-gallery-heading h1 {
  margin: 0;
  font-size: clamp(24px, 2.5vw, 30px);
  font-weight: 650;
  line-height: 1.3;
}
.pose-gallery-heading-actions,
.pose-gallery-tabs,
.pose-gallery-filters,
.pose-gallery-result {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
}
.pose-gallery-heading-actions {
  justify-content: flex-end;
}
.pose-gallery-heading-actions > .button {
  flex: none;
}
.pose-gallery-tabs {
  border-bottom: 1px solid var(--line);
  gap: 24px;
  align-items: stretch;
}
.pose-gallery-tabs button {
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  background: transparent;
  color: var(--muted);
  min-height: 40px;
  padding: 0 0 11px;
  font-weight: 550;
  font-size: 14px;
}
.pose-gallery-tabs span {
  margin-left: 4px;
  font-size: 12px;
  font-weight: 450;
}
.pose-gallery-tabs button[aria-pressed='true'] {
  border-bottom-color: var(--ink);
  color: var(--ink);
}
.pose-gallery-filter-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.pose-gallery-search {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 1 1 250px;
  max-width: 442px;
  min-width: 0;
  min-height: 40px;
  padding: 0 10px;
  border-radius: var(--control-radius);
  border: 1px solid var(--line);
  background: var(--white);
  color: var(--muted);
}
.pose-gallery-search > svg {
  width: 17px;
  height: 17px;
  flex-shrink: 0;
}
.pose-gallery-search > input {
  width: 100%;
  min-width: 0;
  min-height: 38px;
  border: 0;
  background: transparent;
  color: var(--ink);
  font: inherit;
}
.pose-gallery-search:focus-within > svg {
  color: var(--accent);
}
.pose-gallery-search > input:focus {
  outline: none;
  box-shadow: none;
}
.pose-gallery-filters :deep(.studio-select) {
  min-width: 116px;
}
.pose-gallery-result {
  color: var(--muted);
  font-size: 12px;
}
.pose-gallery-result .text-button {
  min-height: 36px;
  padding: 0 5px;
}
.pose-gallery-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  align-items: stretch;
  gap: 17px;
  scroll-margin-top: calc(var(--header-height, 64px) + 12px);
}
.pose-gallery-grid:focus {
  outline: none;
}
.pose-gallery-pagination {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 4px 0 12px;
}
.pose-gallery-pagination .button {
  min-width: 36px;
  min-height: 36px;
  padding: 4px;
  font-variant-numeric: tabular-nums;
}
.pose-gallery-page[aria-current='page'] {
  background: var(--accent-tint);
  color: var(--accent);
  font-weight: 650;
}
.pose-gallery-empty {
  display: flex;
  min-height: 230px;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 12px;
  text-align: center;
  padding: 26px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--white);
}
.pose-gallery-empty h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 550;
}
.pose-gallery-empty p {
  margin: 0;
  font-size: 14px;
  color: var(--muted);
}
@media (max-width: 680px) {
  .pose-gallery {
    gap: 16px;
  }
  .pose-gallery-heading {
    align-items: flex-start;
    flex-direction: column;
  }
  .pose-gallery-heading-actions {
    justify-content: flex-start;
  }
  .pose-gallery-search {
    flex-basis: 100%;
    max-width: none;
  }
  .pose-gallery-filters {
    display: grid;
    flex: 1 1 100%;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .pose-gallery-filters :deep(.studio-select) {
    min-width: 0;
  }
  .pose-gallery-filters :deep(.studio-select-trigger) {
    font-size: 12px;
  }
  .pose-gallery-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}
@media (max-width: 355px) {
  .pose-gallery-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
