<script setup lang="ts">
/** 真实案例卡片只显示来源图片；加载失败明确反馈，不用装饰图冒充效果。 */
import { ref, watch } from 'vue'
import { IconBookmark, IconBookmarkFilled, IconPhotoOff, IconPhotoPlus } from '@tabler/icons-vue'
import type { LibraryItem } from '../types'
const props = defineProps<{ item: LibraryItem; busy?: boolean; eager?: boolean }>()
const emit = defineEmits<{ open: [item: LibraryItem]; favorite: [item: LibraryItem] }>()
const imageFailed = ref(false)
watch(
  () => props.item.cover_url,
  () => {
    imageFailed.value = false
  },
)
const sourceLabel = (name: string) =>
  name === 'Banana Prompt Quicker'
    ? 'Banana'
    : name.startsWith('GPT Image 2')
      ? 'GPT Image 2'
      : name
</script>
<template>
  <article class="library-card" :data-category="item.category">
    <button
      class="library-card-open"
      type="button"
      :aria-label="`查看灵感 ${item.title}`"
      @click="emit('open', item)"
    >
      <span class="library-card-cover">
        <img
          v-if="item.cover_url && !imageFailed"
          :src="item.cover_url"
          :alt="`${item.title}案例原图`"
          :width="item.images?.[0]?.width || undefined"
          :height="item.images?.[0]?.height || undefined"
          :loading="eager ? 'eager' : 'lazy'"
          decoding="async"
          referrerpolicy="no-referrer"
          @error="imageFailed = true"
        />
        <span v-else class="library-cover-empty"
          ><IconPhotoOff /><span>{{
            imageFailed ? '原图暂未加载' : '该案例未提供预览图'
          }}</span></span
        >
        <span v-if="item.requires_reference" class="library-reference-tag"
          ><IconPhotoPlus />参考图创作</span
        >
      </span>
      <span class="library-card-copy"
        ><span class="library-card-category"
          >{{ item.category }}<small>{{ sourceLabel(item.source_name) }}</small></span
        ><strong>{{ item.title }}</strong></span
      >
    </button>
    <footer class="library-card-footer">
      <span :title="item.author">{{ item.author || item.source_name }}</span><button
        class="library-save"
        type="button"
        :aria-label="`${item.favorite ? '取消收藏' : '收藏'} ${item.title}`"
        :aria-pressed="item.favorite"
        :disabled="busy"
        @click="emit('favorite', item)"
      >
        <IconBookmarkFilled v-if="item.favorite" /><IconBookmark v-else />
      </button>
    </footer>
  </article>
</template>
<style scoped>
.library-card {
  display: inline-block;
  vertical-align: top;
  break-inside: avoid;
  width: 100%;
  min-width: 0;
  overflow: hidden;
  margin-bottom: 18px;
  border: 1px solid var(--line);
  border-radius: 15px;
  background: #fff;
  transition:
    border-color 0.18s,
    box-shadow 0.18s;
}
.library-card:hover {
  border-color: #b6cee9;
  box-shadow: 0 6px 20px #253a5010;
}
.library-card-open {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  text-align: left;
}
.library-card-open:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: -3px;
  border-radius: 15px;
}
.library-card-cover {
  display: block;
  position: relative;
  overflow: hidden;
  min-height: 130px;
  background: #f4f5f7;
}
.library-card-cover img {
  display: block;
  width: 100%;
  height: auto;
  max-height: 470px;
  object-fit: contain;
  transition: transform 0.3s;
}
.library-card-open:hover img {
  transform: scale(1.015);
}
.library-cover-empty {
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 12px;
  min-height: 180px;
  color: var(--muted);
  font-size: 11px;
}
.library-cover-empty svg {
  width: 28px;
  height: 28px;
}
.library-reference-tag {
  position: absolute;
  left: 10px;
  bottom: 10px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 7px;
  border-radius: 6px;
  background: #fffffff0;
  color: #40556e;
  font-size: 9px;
}
.library-reference-tag svg {
  width: 12px;
  height: 12px;
}
.library-card-copy {
  display: grid;
  gap: 8px;
  padding: 14px 14px 2px;
}
.library-card-category {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 5px;
  color: var(--blue);
  font-size: 10px;
}
.library-card-category small {
  color: #8a94a2;
  font-size: 9px;
}
.library-card-copy strong {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.6;
}
.library-card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 3px 9px 8px 14px;
}
.library-card-footer > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #8a94a2;
  font-size: 10px;
}
.library-save {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: none;
  border: 0;
  border-radius: 50%;
  color: #7e8b9c;
  background: none;
}
.library-save:hover {
  background: var(--panel);
  color: var(--blue);
}
.library-save[aria-pressed='true'] {
  color: var(--blue);
}
.library-save svg {
  width: 16px;
  height: 16px;
}
@media (prefers-reduced-motion: reduce) {
  .library-card,
  .library-card-cover img {
    transition: none;
  }
}
</style>
