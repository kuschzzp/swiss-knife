<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  IconArrowRight,
  IconCopy,
  IconEdit,
  IconPhoto,
  IconPlus,
  IconTrash,
} from '@tabler/icons-vue'
import { sceneThumbnail } from './sceneThumbnails'
import type { ScenePoseDocument } from './sceneTypes'

export interface GalleryCardView {
  id: string
  label: string
  scene: ScenePoseDocument
}

const props = defineProps<{
  name: string
  description: string
  badges: string[]
  scene?: ScenePoseDocument
  thumbnail?: string
  views?: GalleryCardView[]
  defaultView?: string
  busy?: boolean
  editable?: boolean
  deletable?: boolean
  applyLabel?: string
}>()

const emit = defineEmits<{
  use: [scene: ScenePoseDocument | undefined]
  edit: [scene: ScenePoseDocument | undefined]
  copy: [scene: ScenePoseDocument]
  apply: [scene: ScenePoseDocument]
  delete: []
}>()

const preview = ref<HTMLButtonElement>()
const loaded = ref(false)
const source = ref('')
const failed = ref(false)
const selectedView = ref(props.defaultView ?? '')
const alternate = computed(() => props.views?.find((view) => view.id === selectedView.value))
const currentScene = computed(() => alternate.value?.scene ?? props.scene)
const savedImage = computed(() => (alternate.value ? '' : (props.thumbnail ?? '')))
const viewLabel = computed(() => alternate.value?.label)
const backdrop = computed(() => {
  if (savedImage.value) return undefined
  return currentScene.value?.renderMode === 'depth' ? 'depth' : currentScene.value?.background
})
let observer: IntersectionObserver | undefined

onMounted(() => {
  if (!preview.value || typeof IntersectionObserver === 'undefined') {
    loaded.value = true
    return
  }
  observer = new IntersectionObserver(
    ([entry]) => {
      if (entry?.isIntersecting) {
        loaded.value = true
        observer?.disconnect()
      }
    },
    { rootMargin: '200px' },
  )
  observer.observe(preview.value)
})
onUnmounted(() => observer?.disconnect())

watch(
  [loaded, currentScene, savedImage],
  async ([visible, scene, image], _, onCleanup) => {
    let current = true
    onCleanup(() => {
      current = false
    })
    source.value = image
    failed.value = false
    if (!visible || image || !scene) return
    try {
      const result = await sceneThumbnail(scene)
      if (current) source.value = result
    } catch {
      if (current) failed.value = true
    }
  },
  { immediate: true },
)

function useCurrent() {
  emit('use', savedImage.value ? undefined : currentScene.value)
}

function editCurrent() {
  if (props.editable) emit('edit', currentScene.value)
  else useFigure('copy')
}

function useFigure(action: 'copy' | 'apply') {
  const scene = currentScene.value
  if (!scene) return
  if (action === 'copy') emit('copy', scene)
  else emit('apply', scene)
}

function imageFailed() {
  source.value = ''
  failed.value = true
}
</script>

<template>
  <article class="pose-card">
    <button
      ref="preview"
      class="pose-card-preview"
      type="button"
      :disabled="busy"
      :data-backdrop="backdrop"
      :aria-label="`编辑${name}${viewLabel ? `的${viewLabel}视角` : ''}`"
      @click="editCurrent"
    >
      <img
        v-if="source"
        :src="source"
        :alt="`${name}${viewLabel ? ` · ${viewLabel}` : ''}`"
        loading="lazy"
        decoding="async"
        @error="imageFailed"
      />
      <span v-else-if="failed" class="pose-card-placeholder"
        ><IconPhoto aria-hidden="true" />无法显示预览</span
      >
      <span v-else-if="loaded" class="spinner" aria-label="正在绘制预览"></span>
    </button>

    <div
      v-if="views?.length"
      class="pose-card-views"
      role="group"
      :aria-label="`${name}的预览视角`"
    >
      <button
        v-if="thumbnail"
        type="button"
        :aria-pressed="selectedView === ''"
        @click="selectedView = ''"
      >
        原视角
      </button>
      <button
        v-for="view in views"
        :key="view.id"
        type="button"
        :title="view.label"
        :aria-pressed="selectedView === view.id"
        @click="selectedView = view.id"
      >
        {{ view.label }}
      </button>
    </div>

    <div class="pose-card-content">
      <div class="pose-card-title">
        <h2>{{ name }}</h2>
        <button
          v-if="deletable"
          class="icon-button pose-card-delete"
          type="button"
          :disabled="busy"
          :aria-label="`删除姿势 ${name}`"
          title="删除姿势"
          @click="emit('delete')"
        >
          <IconTrash aria-hidden="true" />
        </button>
      </div>
      <p v-if="badges.length" class="pose-card-meta">{{ badges.join(' · ') }}</p>
      <p class="pose-card-description">{{ description }}</p>
    </div>
    <div class="pose-card-actions">
      <button
        v-if="editable"
        class="button secondary"
        type="button"
        :disabled="busy"
        @click="editCurrent"
      >
        <IconEdit aria-hidden="true" />{{ currentScene ? '编辑' : '提取并编辑' }}
      </button>
      <button
        v-if="currentScene"
        class="button secondary"
        type="button"
        :disabled="busy"
        @click="useFigure('copy')"
      >
        <IconCopy aria-hidden="true" />{{ editable ? '复制' : '编辑副本' }}
      </button>
      <button
        v-if="applyLabel && currentScene"
        class="button secondary"
        type="button"
        :disabled="busy"
        @click="useFigure('apply')"
      >
        <IconPlus aria-hidden="true" />{{ applyLabel }}
      </button>
      <button
        class="button secondary pose-card-use"
        type="button"
        :disabled="busy"
        @click="useCurrent"
      >
        {{ viewLabel ? '使用此视角' : '使用姿势' }}<IconArrowRight aria-hidden="true" />
      </button>
    </div>
  </article>
</template>

<style scoped>
.pose-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: clip;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--white);
}
.pose-card-preview {
  display: grid;
  place-items: center;
  position: relative;
  width: 100%;
  padding: 0;
  border: 0;
  border-bottom: 1px solid var(--line);
  aspect-ratio: 5 / 4;
  overflow: hidden;
  background: var(--panel);
  color: var(--muted);
}
.pose-card-preview[data-backdrop='paper'] {
  background: #f0f3f7;
}
.pose-card-preview[data-backdrop='white'] {
  background: #fff;
}
.pose-card-preview[data-backdrop='dark'] {
  background: #283243;
}
.pose-card-preview[data-backdrop='depth'] {
  background: #000;
}
.pose-card-preview img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.pose-card-preview .spinner {
  width: 20px;
  height: 20px;
}
.pose-card-placeholder {
  display: grid;
  justify-items: center;
  gap: 8px;
  font-size: 12px;
}
.pose-card-views {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  min-width: 0;
  padding: 7px 8px;
  border-bottom: 1px solid var(--line);
}
.pose-card-views button {
  flex: 1 1 auto;
  max-width: 100%;
  min-height: 32px;
  padding: 3px 5px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.pose-card-views button:hover {
  background: var(--panel);
}
.pose-card-views button[aria-pressed='true'] {
  color: var(--ink);
  background: var(--accent-tint);
  font-weight: 650;
}
.pose-card-content {
  flex: 1;
  min-width: 0;
  padding: 13px 12px 10px;
}
.pose-card-content h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 620;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.pose-card-title {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 6px;
}
.pose-card-delete {
  margin: -7px -5px -5px 0;
  color: var(--muted);
}
.pose-card-delete:hover:not(:disabled),
.pose-card-delete:focus-visible {
  color: var(--danger);
}
.pose-card-meta,
.pose-card-description {
  color: var(--muted);
  font-size: 12px;
  line-height: 1.65;
}
.pose-card-meta {
  margin: 3px 0 8px;
}
.pose-card-description {
  margin: 5px 0 0;
}
.pose-card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 12px 12px;
}
.pose-card-actions .button {
  flex: 1 0 auto;
  min-height: 36px;
  gap: 4px;
  padding: 5px 7px;
  border-radius: 7px;
  font-size: 12px;
}
.pose-card-actions svg {
  width: 14px;
  height: 14px;
}
.pose-card-actions .pose-card-use {
  background: var(--accent-tint);
  color: var(--ink);
}
.pose-card button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}
@media (max-width: 620px) {
  .pose-card-views {
    padding-inline: 5px;
  }
  .pose-card-views button {
    min-height: 33px;
    font-size: 11px;
  }
  .pose-card-content {
    padding-inline: 9px;
  }
  .pose-card-actions {
    padding-inline: 9px;
  }
}
</style>
