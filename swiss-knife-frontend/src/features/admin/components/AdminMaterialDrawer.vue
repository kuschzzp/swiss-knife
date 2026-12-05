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

const props = defineProps<{ item: AdminLibraryItem; busy: boolean }>()
const emit = defineEmits<{ close: []; toggle: [] }>()
const visible = ref(false)
const imageFailed = ref(false)
const copying = ref(false)
let live = true
let opener: HTMLElement | null = null

watch(
  () => props.item.cover_url,
  () => (imageFailed.value = false),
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
    direction="rtl"
    size="620px"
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
          <img
            v-if="item.cover_url && !imageFailed"
            :src="item.cover_url"
            :alt="`${item.title} 效果预览`"
            referrerpolicy="no-referrer"
            @error="imageFailed = true"
          />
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
</template>

<style scoped>
.material-drawer-heading {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.material-drawer-body {
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 20px;
}
.material-drawer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
</style>
