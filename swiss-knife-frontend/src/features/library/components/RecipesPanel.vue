<script setup lang="ts">
import { useErrorToast } from '../../../shared/useErrorToast'

/** 配方列表与删除确认视图；不在组件内构造 API 路径或修改工作台草稿。 */
import { toastInfo } from '../../../shared/toasts'
import { IconBookmark, IconArrowRight, IconTrash } from '@tabler/icons-vue'
import { useRecipes } from '../useRecipes'
import type { LibraryRecipe } from '../types'
import DeleteConfirmation from './DeleteConfirmation.vue'
const props = defineProps<{ busy?: boolean }>()
const emit = defineEmits<{ apply: [recipe: LibraryRecipe]; failed: [error: unknown] }>()
const { rows, loading, error, removing, deleting, load, remove } = useRecipes((cause) =>
  emit('failed', cause),
)

useErrorToast(error)
</script>
<template>
  <section class="recipes-panel">
    <header>
      <button class="button secondary small" type="button" :disabled="loading" @click="load">
        刷新
      </button>
    </header>

    <p v-if="loading" class="recipe-empty" role="status">正在读取配方…</p>
    <div v-else-if="!rows.length" class="recipe-empty">
      <IconBookmark />
      <h3>把满意的创作存成配方</h3>
      <p>工作台的“保存配方”会把提示词和设置留在这里。</p>
    </div>
    <div v-else class="recipe-grid">
      <article v-for="item in rows" :key="item.id">
        <div class="recipe-heading">
          <span><IconBookmark /></span>
          <h3>{{ item.name }}</h3>
          <button
            class="icon-button"
            type="button"
            :aria-label="`删除配方 ${item.name}`"
            @click="removing = item"
          >
            <IconTrash />
          </button>
        </div>
        <p class="recipe-excerpt">{{ item.prompt }}</p>
        <div class="recipe-facts">
          <span>{{ item.options.size === 'auto' ? '自动比例' : item.options.size }}</span><span
            >{{ item.options.count }} 张</span
          ><span v-if="item.reference_assets?.some(Boolean) || item.reference_asset"
            >含 {{ item.reference_assets?.filter(Boolean).length || 1 }} 张参考素材</span
          >
        </div>
        <button
          v-if="item.reference_missing || (item.requires_reference && !item.reference_asset)"
          class="text-button"
          type="button"
          @click="toastInfo('原参考图未保存或已不可用，可以直接套用提示词，也可以重新上传参考图。')"
        >
          参考图说明
        </button>
        <button
          class="button secondary"
          type="button"
          :disabled="props.busy"
          @click="emit('apply', item)"
        >
          套用配方<IconArrowRight />
        </button>
      </article>
    </div>
    <DeleteConfirmation
      v-if="removing"
      :name="removing.name"
      description="仅删除这份配方，关联的个人素材与生成记录会保留。"
      :busy="deleting"
      :error="error"
      @close="removing = null"
      @confirm="remove"
    />
  </section>
</template>
<style scoped>
.recipes-panel {
  display: grid;
  gap: 24px;
}
.recipes-panel > header {
  display: flex;
  justify-content: flex-end;
  gap: 18px;
}
.recipes-panel h2 {
  font-size: 20px;
}
.recipes-panel header p {
  margin-top: 7px;
  font-size: 14px;
  color: var(--muted);
  line-height: 1.8;
}
.recipe-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 18px;
}
.recipe-grid article {
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-width: 0;
  padding: 24px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
}
.recipe-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}
.recipe-heading > span {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  color: var(--blue);
  background: var(--blue-tint);
  flex: none;
}
.recipe-heading h3 {
  font-size: 14px;
  overflow-wrap: anywhere;
  flex: 1;
}
.recipe-heading > .icon-button {
  width: 30px;
  min-height: 30px;
  color: var(--muted);
}
.recipe-heading > .icon-button svg {
  width: 14px;
  height: 14px;
}
.recipe-excerpt {
  font-size: 14px;
  line-height: 1.8;
  color: var(--muted);
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.recipe-facts {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  font-size: 12px;
  color: var(--muted);
}
.recipe-facts span {
  padding: 4px 6px;
  border-radius: 5px;
  background: var(--panel);
}
.recipe-grid article > .button {
  margin-top: auto;
  justify-content: space-between;
}
.recipe-warning {
  font-size: 13px;
  line-height: 1.7;
  color: #967338;
}
.recipe-empty {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 13px;
  min-height: 260px;
  padding: 30px;
  text-align: center;
  border: 1px solid var(--line);
  border-radius: 12px;
  color: var(--muted);
  font-size: 14px;
}
.recipe-empty > svg {
  width: 30px;
  height: 30px;
}
.recipe-empty h3 {
  font-size: 16px;
  font-weight: 550;
}
@media (max-width: 980px) {
  .recipe-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 540px) {
  .recipe-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
