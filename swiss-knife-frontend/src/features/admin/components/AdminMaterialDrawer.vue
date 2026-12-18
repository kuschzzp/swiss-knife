<script setup lang="ts">
/**
 * 素材详情采用独立抽屉，基于 ElDrawer 实现右侧滑出。
 * 头尾固定、正文单独滚动；封面始终完整显示。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { IconCopy, IconExternalLink, IconEye, IconEyeOff } from '@tabler/icons-vue'
import MarkdownContent from '../../../components/MarkdownContent.vue'
import LibraryCoverPlaceholder from '../../library/components/LibraryCoverPlaceholder.vue'
import { toastError, toastSuccess } from '../../../shared/toasts'
import type { AdminLibraryItem } from '../library/types'
import StudioDrawer from '../../../components/StudioDrawer.vue'
import ImageViewer from '../../../components/ImageViewer.vue'

const props = defineProps<{ item: AdminLibraryItem; busy: boolean }>()
const emit = defineEmits<{ close: []; toggle: [] }>()
const visible = ref(false)
const imageFailed = ref(false)
const copying = ref(false)
const preview = ref<string | null>(null)
let live = true
let opener: HTMLElement | null = null

watch(
  () => props.item.cover_url,
  () => {
    imageFailed.value = false
    preview.value = null
  },
)

async function copyPrompt() {
  if (copying.value) return
  copying.value = true
  try {
    await navigator.clipboard.writeText(props.item.prompt)
    if (live) toastSuccess('已复制提示词。')
  } catch {
    if (live) toastError('复制失败，请选中提示词手动复制。')
  } finally {
    if (live) copying.value = false
  }
}

onMounted(() => {
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  visible.value = true
})
function handleClose() {
  visible.value = false
  emit('close')
}
onBeforeUnmount(() => {
  live = false
  if (opener?.isConnected) opener.focus({ preventScroll: true })
})
</script>

<template>
  <StudioDrawer
    v-model="visible"
    append-to-body
    class="material-detail-drawer"
    direction="rtl"
    size="min(620px, 100vw)"
    :title="'素材详情'"
    @close="handleClose"
  >
    <template #header>
      <div class="material-drawer-heading">
        <h2>素材详情</h2>
        <span
          class="admin-badge"
          :data-state="item.status === 'published' ? 'succeeded' : 'disabled'"
          >{{ item.status === 'published' ? '展示中' : '已隐藏' }}</span
        >
      </div>
    </template>
    <div class="material-drawer-body">
      <div class="material-identity">
        <p class="material-eyebrow">{{ item.category || '灵感素材' }}</p>
        <h3 class="material-name">{{ item.title }}</h3>
        <div v-if="item.tags.length" class="material-tags" aria-label="素材标签">
          <span v-for="tag in item.tags.slice(0, 10)" :key="tag">{{ tag }}</span>
        </div>
      </div>

      <section class="material-section" aria-labelledby="material-preview-heading">
        <div class="material-section-heading">
          <h3 id="material-preview-heading">效果预览</h3>
          <span>示例图</span>
        </div>
        <div class="material-cover">
          <button
            v-if="item.cover_url && !imageFailed"
            type="button"
            class="material-cover-preview"
            aria-label="放大查看素材效果图"
            @click="preview = item.cover_url"
          >
            <img
              :src="item.cover_url"
              :alt="`${item.title} 效果预览`"
              referrerpolicy="no-referrer"
              @error="imageFailed = true"
            />
          </button>
          <div v-else class="material-cover-empty" role="status">
            <LibraryCoverPlaceholder />
            <span>{{ imageFailed ? '预览图暂时无法加载' : '该素材暂无预览图' }}</span>
          </div>
        </div>
      </section>

      <section class="material-section material-prompt" aria-labelledby="material-prompt-heading">
        <div class="material-section-heading">
          <h3 id="material-prompt-heading">完整提示词</h3>
          <ElButton size="small" :disabled="copying || !item.prompt" @click="copyPrompt">
            <IconCopy aria-hidden="true" />{{ copying ? '复制中…' : '复制提示词' }}
          </ElButton>
        </div>
        <MarkdownContent v-if="item.prompt" :content="item.prompt" />
        <p v-else class="material-note">该素材暂无提示词。</p>
      </section>

      <section
        class="material-section material-provenance"
        aria-labelledby="material-source-heading"
      >
        <div class="material-section-heading">
          <h3 id="material-source-heading">来源信息</h3>
        </div>
        <dl class="material-facts">
          <div>
            <dt>素材来源</dt>
            <dd>{{ item.source_name || '未标注' }}</dd>
          </div>
          <div>
            <dt>原作者</dt>
            <dd>{{ item.author || '未署名' }}</dd>
          </div>
          <div v-if="item.source_url" class="material-source-link">
            <dt>原始页面</dt>
            <dd>
              <a
                :href="item.source_url"
                :title="item.source_url"
                target="_blank"
                rel="noopener noreferrer"
              >
                查看原页面<IconExternalLink aria-hidden="true" />
              </a>
            </dd>
          </div>
        </dl>
      </section>
    </div>
    <template #footer>
      <div class="material-drawer-footer">
        <p class="material-note">
          {{
            item.status === 'published'
              ? '隐藏后将不在前台展示，可随时恢复。'
              : '恢复后将在前台素材库中展示。'
          }}
        </p>
        <ElButton :disabled="busy" @click="emit('toggle')">
          <component :is="item.status === 'published' ? IconEyeOff : IconEye" aria-hidden="true" />
          {{ busy ? '更新中…' : item.status === 'published' ? '隐藏素材' : '恢复展示' }}
        </ElButton>
      </div>
    </template>
  </StudioDrawer>
  <ImageViewer :url="preview" label="素材效果图" open-in-new-tab @close="preview = null" />
</template>

<style scoped>
:global(.material-detail-drawer) {
  color: var(--ink);
}
:global(.material-detail-drawer > .el-drawer__header) {
  margin: 0;
  padding: 20px 24px;
  border-bottom: 1px solid var(--line);
  color: var(--ink);
}
:global(.material-detail-drawer > .el-drawer__body) {
  padding: 0;
}
:global(.material-detail-drawer > .el-drawer__footer) {
  padding: 16px 24px;
  border-top: 1px solid var(--line);
}
.material-cover-preview {
  display: block;
  width: 100%;
  height: 240px;
  padding: 0;
  overflow: hidden;
  border: 0;
  background: var(--canvas);
  cursor: zoom-in;
}
.material-cover-preview img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.material-cover {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 10px;
}
.material-cover-empty {
  position: relative;
  display: grid;
  place-items: center;
  height: 180px;
  background: var(--canvas);
}
.material-cover-empty > span {
  position: relative;
  color: var(--muted);
  font-size: 13px;
}
.material-drawer-heading {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.material-drawer-heading h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}
.material-drawer-body {
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 24px;
}
.material-identity {
  min-width: 0;
}
.material-eyebrow {
  margin: 0 0 8px;
  color: var(--muted);
  font-size: 12px;
}
.material-name {
  margin: 0;
  font-size: 20px;
  line-height: 1.5;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.material-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}
.material-tags span {
  padding: 3px 8px;
  border-radius: 5px;
  background: var(--panel);
  color: var(--muted);
  font-size: 12px;
}
.material-section {
  display: grid;
  gap: 12px;
  min-width: 0;
}
.material-section + .material-section {
  padding-top: 24px;
  border-top: 1px solid var(--line);
}
.material-section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.material-section-heading h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}
.material-section-heading > span,
.material-note {
  margin: 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}
.material-facts {
  display: grid;
  gap: 12px;
  margin: 0;
  font-size: 13px;
  line-height: 1.7;
}
.material-facts > div {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr);
  gap: 12px;
}
.material-facts dt {
  color: var(--muted);
}
.material-facts dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.material-source-link a {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--accent);
}
.material-source-link svg {
  width: 15px;
  height: 15px;
}
.material-drawer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
@media (max-width: 600px) {
  :global(.material-detail-drawer > .el-drawer__header),
  :global(.material-detail-drawer > .el-drawer__footer),
  .material-drawer-body {
    padding: 16px;
  }
  .material-cover-preview {
    height: 200px;
  }
  .material-name {
    font-size: 18px;
  }
}
</style>
