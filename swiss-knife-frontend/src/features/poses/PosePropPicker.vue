<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  IconArmchair,
  IconEyeglass,
  IconPlus,
  IconSearch,
  IconShoppingBag,
  IconUmbrella,
  IconX,
} from '@tabler/icons-vue'
import LibraryDialog from '../library/components/LibraryDialog.vue'
import { createScene } from './sceneDocument.ts'
import { scenePropCatalog } from './sceneProps.ts'
import { sceneThumbnail } from './sceneThumbnails.ts'
import type { ScenePropKind, Vec3 } from './sceneTypes.ts'

const emit = defineEmits<{ close: []; select: [kind: ScenePropKind] }>()

type CatalogProp = (typeof scenePropCatalog)[number]
type Category = CatalogProp['category']

const categories = [...new Set(scenePropCatalog.map((item) => item.category))]
const categoryIcons = {
  家具与支撑: IconArmchair,
  面部与配饰: IconEyeglass,
  手持道具: IconUmbrella,
  随身物品: IconShoppingBag,
} satisfies Record<Category, unknown>

const query = ref('')
const category = ref<Category>()
const previews = ref<Partial<Record<ScenePropKind, string>>>({})
const rejected = new Set<ScenePropKind>()
const visible = computed(() => {
  const terms = query.value.normalize('NFKC').trim().toLowerCase().split(/\s+/u).filter(Boolean)
  return scenePropCatalog.filter((item) => {
    if (category.value && item.category !== category.value) return false
    const haystack = [item.label, item.kind, item.category, ...item.keywords]
      .join(' ')
      .toLowerCase()
    return terms.every((term) => haystack.includes(term))
  })
})

function resetFilters() {
  query.value = ''
  category.value = undefined
}

function previewScene(item: CatalogProp) {
  const scene = createScene(item.label)
  scene.figures[0]!.visible = false
  scene.props = [
    {
      id: item.kind,
      kind: item.kind,
      position: [0, 0, 0],
      rotation: { x: 0, y: 0, z: 0 },
      scale: [1, 1, 1],
    },
  ]
  scene.grid = false
  scene.ratio = 'square'
  const [min, max] = item.bounds
  const target: Vec3 = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2]
  const size = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2])
  const distance = Math.max(0.26, size * 2.5)
  scene.camera = {
    target,
    position: [target[0] + distance * 0.4, target[1] + distance * 0.28, target[2] + distance],
    zoom: 1,
  }
  return scene
}

watch(
  visible,
  async (items, _, onCleanup) => {
    let active = true
    onCleanup(() => {
      active = false
    })
    for (const item of items) {
      if (!active) return
      if (previews.value[item.kind] || rejected.has(item.kind)) continue
      try {
        const source = await sceneThumbnail(previewScene(item))
        if (active) previews.value[item.kind] = source
      } catch {
        if (active) rejected.add(item.kind)
      }
    }
  },
  { immediate: true },
)
</script>

<template>
  <LibraryDialog title="道具素材" @close="emit('close')">
    <div class="scene-prop-library">
      <div class="scene-prop-search" role="search" aria-label="搜索道具素材">
        <IconSearch aria-hidden="true" />
        <input
          v-model="query"
          type="search"
          aria-label="搜索道具"
          placeholder="搜索道具，例如眼镜、雨伞"
        />
        <button
          v-if="query"
          class="icon-button"
          type="button"
          aria-label="清除搜索"
          @click="query = ''"
        >
          <IconX aria-hidden="true" />
        </button>
      </div>

      <div class="scene-prop-filters" role="group" aria-label="道具分类">
        <button type="button" :aria-pressed="!category" @click="category = undefined">全部</button>
        <button
          v-for="item in categories"
          :key="item"
          type="button"
          :aria-pressed="category === item"
          @click="category = item"
        >
          {{ item }}
        </button>
      </div>

      <ul v-if="visible.length" class="scene-prop-grid" aria-label="可添加的道具">
        <li v-for="item in visible" :key="item.kind">
          <button
            type="button"
            class="scene-prop-card"
            :aria-label="`添加${item.label}`"
            @click="emit('select', item.kind)"
          >
            <span class="scene-prop-preview" aria-hidden="true">
              <img v-if="previews[item.kind]" :src="previews[item.kind]" alt="" decoding="async" />
              <component :is="categoryIcons[item.category]" v-else aria-hidden="true" />
            </span>
            <span class="scene-prop-summary">
              <span
                ><strong>{{ item.label }}</strong
                ><small>{{ item.category }}</small></span
              >
              <IconPlus aria-hidden="true" />
            </span>
          </button>
        </li>
      </ul>
      <div v-else class="scene-prop-empty" role="status">
        <p>没有找到符合条件的道具。</p>
        <button class="button secondary small" type="button" @click="resetFilters">清除筛选</button>
      </div>
    </div>
  </LibraryDialog>
</template>

<style scoped>
.scene-prop-library {
  display: grid;
  gap: 14px;
  padding: 18px 22px 22px;
}

.scene-prop-search {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 7px;
  min-height: 42px;
  padding-inline: 11px 3px;
  border: 1px solid var(--line);
  border-radius: var(--control-radius);
  background: var(--white);
  color: var(--muted);
}

.scene-prop-search:focus-within {
  color: var(--accent);
}

.scene-prop-search > svg {
  width: 17px;
  height: 17px;
  flex: none;
}

.scene-prop-search input {
  width: 100%;
  min-width: 0;
  padding: 8px 0;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--ink);
  box-shadow: none;
  font-size: 13px;
  caret-color: var(--accent);
}

.scene-prop-search input::-webkit-search-cancel-button {
  appearance: none;
}
.scene-prop-search button {
  min-height: 34px;
  width: 34px;
  flex: 0 0 34px;
}
.scene-prop-search button svg {
  width: 16px;
  height: 16px;
}

.scene-prop-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.scene-prop-filters button {
  min-height: 34px;
  padding: 5px 10px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--muted);
  font-size: 13px;
  font-weight: 550;
}

.scene-prop-filters button:hover,
.scene-prop-filters button[aria-pressed='true'] {
  background: var(--panel);
  color: var(--ink);
}

.scene-prop-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 132px), 1fr));
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.scene-prop-card {
  display: block;
  width: 100%;
  min-width: 0;
  padding: 0;
  overflow: clip;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--white);
  color: var(--ink);
  text-align: start;
}

.scene-prop-card:hover {
  border-color: var(--accent);
}

.scene-prop-preview {
  display: grid;
  position: relative;
  height: 86px;
  place-items: center;
  overflow: hidden;
  background: #f0f3f7;
  color: var(--muted);
}

.scene-prop-preview img {
  position: absolute;
  inset: 0;
  height: 100%;
  width: 100%;
  object-fit: contain;
}
.scene-prop-preview svg {
  width: 25px;
  height: 25px;
}

.scene-prop-summary {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  padding: 8px 9px;
}

.scene-prop-summary strong,
.scene-prop-summary small {
  display: block;
  overflow-wrap: anywhere;
}
.scene-prop-summary strong {
  font-size: 13px;
  font-weight: 600;
}
.scene-prop-summary small {
  color: var(--muted);
  font-size: 11px;
}
.scene-prop-summary svg {
  width: 15px;
  height: 15px;
  flex: none;
  color: var(--accent);
}

.scene-prop-empty {
  padding: 28px 0;
  text-align: center;
  color: var(--muted);
}
.scene-prop-empty p {
  margin: 0 0 10px;
}

@media (max-width: 540px) {
  .scene-prop-library {
    padding-inline: 15px;
  }
}
</style>
