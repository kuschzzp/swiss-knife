<script setup lang="ts">
/** 真实案例卡片只显示来源图片；加载失败明确反馈，不用装饰图冒充效果。 */
import { ref, watch } from 'vue'
import { IconBookmark, IconBookmarkFilled, IconPhotoPlus } from '@tabler/icons-vue'
import type { LibraryItem } from '../types'
import LibraryCoverPlaceholder from './LibraryCoverPlaceholder.vue'
const props = defineProps<{
  item: LibraryItem
  busy?: boolean
  eager?: boolean
  uniform?: boolean
}>()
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
  <article
    class="library-card"
    :class="{ 'uniform-cover': uniform }"
    :data-category="item.category"
  >
    <ElButton
      link
      class="studio-action library-card-open"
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
          ><LibraryCoverPlaceholder /><span>{{
            imageFailed ? '原图暂未加载' : '该案例未提供预览图'
          }}</span></span
        >
        <span v-if="item.requires_reference" class="library-reference-tag"
          ><IconPhotoPlus />建议参考图</span
        >
      </span>
      <span class="library-card-copy"
        ><span class="library-card-category"
          >{{ item.category }}<small>{{ sourceLabel(item.source_name) }}</small></span
        ><strong>{{ item.title }}</strong></span
      >
    </ElButton>
    <footer class="library-card-footer">
      <span :title="item.author">{{ item.author || item.source_name }}</span><ElButton
        link
        class="studio-action library-save"
        :aria-label="`${item.favorite ? '取消收藏' : '收藏'} ${item.title}`"
        :aria-pressed="item.favorite"
        :disabled="busy"
        @click="emit('favorite', item)"
      >
        <IconBookmarkFilled v-if="item.favorite" /><IconBookmark v-else />
      </ElButton>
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
  margin-bottom: 28px;
  border: 0;
  border-radius: 10px;
  background: transparent;
}
/* 首页推荐保持整齐画幅，素材库仍按原图比例展示。 */
.library-card.uniform-cover {
  margin-bottom: 0;
}
.uniform-cover .library-card-cover {
  aspect-ratio: 4 / 5;
  min-height: 0;
}
.uniform-cover .library-card-cover > img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  max-height: none;
  object-fit: cover;
}
.uniform-cover .library-cover-empty {
  height: 100%;
  min-height: 0;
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
  outline: 2px solid var(--focus-ring);
  outline-offset: 4px;
  border-radius: 10px;
}
.library-card-cover {
  display: block;
  position: relative;
  overflow: hidden;
  min-height: 150px;
  border-radius: 10px;
  background: #eef1f1;
}
.library-card-cover img {
  display: block;
  width: 100%;
  height: auto;
  max-height: 500px;
  object-fit: contain;
  transition: transform 0.35s;
}
.library-card-open:hover img {
  transform: scale(1.025);
}
.library-cover-empty {
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 14px;
  min-height: 210px;
  padding: 20px;
  color: var(--muted);
  font-size: 13px;
  text-align: center;
}
.library-reference-tag {
  position: absolute;
  left: 12px;
  bottom: 12px;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 8px;
  border-radius: 5px;
  background: #fffffff0;
  color: #275565;
  font-size: 11px;
}
.library-reference-tag svg {
  width: 14px;
  height: 14px;
}
.library-card-copy {
  display: grid;
  gap: 7px;
  padding: 14px 1px 0;
}
.library-card-category {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: #275565;
  font-size: 11px;
  line-height: 1.6;
}
.library-card-category small {
  color: var(--muted);
  font-size: 11px;
}
.library-card-copy strong {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 14px;
  font-weight: 550;
  line-height: 1.7;
  overflow-wrap: anywhere;
}
.library-card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 3px 0 0 1px;
}
.library-card-footer > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--muted);
  font-size: 11px;
}
.library-save {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: none;
  border: 0;
  border-radius: 7px;
  color: var(--muted);
  background: none;
}
.library-save:hover {
  background: #eaf0f0;
  color: #275565;
}
.library-save[aria-pressed='true'] {
  color: #275565;
}
.library-save svg {
  width: 17px;
  height: 17px;
}
@media (max-width: 600px) {
  .library-card {
    margin-bottom: 22px;
  }
  .library-card-cover {
    min-height: 120px;
  }
  .library-card-copy strong {
    font-size: 13px;
  }
  .library-card-category {
    flex-wrap: wrap;
    gap: 2px 8px;
  }
  .library-reference-tag {
    left: 8px;
    bottom: 8px;
    font-size: 10px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .library-card-cover img {
    transition: none;
  }
}
</style>
