<script setup lang="ts">
import { useErrorToast } from '../../shared/useErrorToast'

/** 工作台内的素材选择容器；标签切换只切换功能面板，套用与账号协调交给调用方。 */
import { ref } from 'vue'
import type {
  ApplyMode,
  LibraryItem,
  LibraryAsset,
  LibraryRecipe,
  TemplateValues,
  LibraryView,
} from './types'
import LibraryDialog from './components/LibraryDialog.vue'
import CatalogBrowser from './components/CatalogBrowser.vue'
import AssetsPanel from './components/AssetsPanel.vue'
import RecipesPanel from './components/RecipesPanel.vue'
const props = withDefaults(
  defineProps<{
    busy?: boolean
    error?: string
    initialTab?: 'discover' | 'assets' | 'favorites' | 'recipes'
  }>(),
  { busy: false, error: '', initialTab: 'discover' },
)
const emit = defineEmits<{
  close: []
  apply: [item: LibraryItem, values: TemplateValues, mode: ApplyMode]
  selectAsset: [asset: LibraryAsset]
  applyRecipe: [recipe: LibraryRecipe]
  failed: [cause: unknown]
}>()
const tab = ref<LibraryView>(props.initialTab)
const tabs: { id: LibraryView; name: string }[] = [
  { id: 'discover', name: '灵感案例' },
  { id: 'favorites', name: '我的收藏' },
  { id: 'assets', name: '我的素材' },
  { id: 'recipes', name: '创作配方' },
]

useErrorToast(() => props.error)
</script>
<template>
  <LibraryDialog title="从素材库开始创作" :busy="busy" wide @close="emit('close')"
    ><div class="picker-content">
      <nav class="picker-tabs" aria-label="素材面板分类">
        <button
          v-for="item in tabs"
          :key="item.id"
          type="button"
          :aria-pressed="tab === item.id"
          :disabled="busy"
          @click="tab = item.id"
        >
          {{ item.name }}
        </button>
      </nav>

      <AssetsPanel
        v-if="tab === 'assets'"
        compact
        :busy="busy"
        @select="emit('selectAsset', $event)"
        @failed="emit('failed', $event)"
      /><RecipesPanel
        v-else-if="tab === 'recipes'"
        :busy="busy"
        @apply="emit('applyRecipe', $event)"
        @failed="emit('failed', $event)"
      /><CatalogBrowser
        v-else
        :key="tab"
        compact
        :favorites="tab === 'favorites'"
        :busy="busy"
        @apply="(item, values, mode) => emit('apply', item, values, mode)"
        @failed="emit('failed', $event)"
      /></div
  ></LibraryDialog>
</template>
<style scoped>
.picker-content {
  display: grid;
  gap: 22px;
  padding: 22px;
  min-height: 400px;
}
.picker-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  border-bottom: 1px solid var(--line);
  padding-bottom: 0;
}
.picker-tabs button {
  padding: 8px 0 15px;
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  color: var(--muted);
  background: none;
  font-size: 14px;
}
.picker-tabs button[aria-pressed='true'] {
  background: transparent;
  border-bottom-color: var(--ink);
  color: var(--ink);
}
@media (max-width: 540px) {
  .picker-content {
    padding: 16px;
    gap: 16px;
  }
  .picker-tabs {
    gap: 4px;
  }
  .picker-tabs button {
    padding: 7px 9px;
    font-size: 13px;
  }
}
</style>
