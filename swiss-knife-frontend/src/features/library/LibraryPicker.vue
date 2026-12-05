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
      <ElSegmented
        v-model="tab"
        :options="tabs.map((item) => ({ label: item.name, value: item.id }))"
        :disabled="busy"
        aria-label="素材面板分类"
      />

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
.picker-content > .el-segmented {
  justify-self: start;
}
@media (max-width: 540px) {
  .picker-content {
    padding: 16px;
    gap: 16px;
  }
}
</style>
