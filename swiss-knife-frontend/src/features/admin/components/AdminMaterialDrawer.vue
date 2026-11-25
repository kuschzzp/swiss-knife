<script setup lang="ts">
/**
 * 素材详情采用独立抽屉，避免与生成记录的图片容器样式相互耦合。
 * 头尾固定、正文单独滚动；封面始终完整显示且不参与提示词区域的高度分配。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { IconCopy, IconExternalLink, IconEye, IconEyeOff, IconX } from '@tabler/icons-vue'
import MarkdownContent from '../../../components/MarkdownContent.vue'
import LibraryCoverPlaceholder from '../../library/components/LibraryCoverPlaceholder.vue'
import { toastError, toastSuccess } from '../../../shared/toasts'
import type { AdminLibraryItem } from '../library/types'

const props = defineProps<{ item: AdminLibraryItem; busy: boolean }>()
const emit = defineEmits<{ close: []; toggle: [] }>()
const dialog = ref<HTMLDialogElement>()
const imageFailed = ref(false)
const copying = ref(false)
const backdropPressed = ref(false)
let opener: HTMLElement | null = null
let previousOverflow = ''
let live = true

watch(
  () => props.item.cover_url,
  () => (imageFailed.value = false),
)

/** 显式闭合键盘循环，避免 Tab 从最后一个操作进入浏览器地址栏后丢失正文位置。 */
function keepFocusInside(event: KeyboardEvent) {
  if (event.key !== 'Tab') return
  const controls = Array.from(
    dialog.value?.querySelectorAll<HTMLElement>(
      'button:not([disabled]), a[href], [tabindex="0"]',
    ) ?? [],
  ).filter((element) => element.getClientRects().length)
  const first = controls[0]
  const last = controls[controls.length - 1]
  if (!first || !last) return
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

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
  // 与后台渠道抽屉一致，使用原生模态约束焦点及背景访问，关闭后恢复触发按钮。
  opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
  previousOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  dialog.value?.showModal()
})
onBeforeUnmount(() => {
  live = false
  dialog.value?.close()
  document.body.style.overflow = previousOverflow
  if (opener?.isConnected) opener.focus({ preventScroll: true })
})
</script>

<template>
  <dialog
    ref="dialog"
    class="admin-dialog admin-material-drawer"
    aria-labelledby="material-drawer-heading"
    @cancel.prevent="emit('close')"
    @keydown="keepFocusInside"
    @pointerdown="backdropPressed = $event.target === $event.currentTarget"
    @click.self="backdropPressed && emit('close')"
  >
    <div class="admin-dialog-layout">
      <header class="admin-dialog-header material-drawer-header">
        <div class="material-drawer-heading">
          <h2 id="material-drawer-heading">素材详情</h2>
          <span
            class="admin-badge"
            :data-state="item.status === 'published' ? 'succeeded' : 'disabled'"
            >{{ item.status === 'published' ? '展示中' : '已隐藏' }}</span
          >
        </div>
        <button
          class="admin-icon-button"
          type="button"
          aria-label="关闭素材详情"
          autofocus
          @click="emit('close')"
        >
          <IconX aria-hidden="true" />
        </button>
      </header>

      <div class="admin-dialog-body material-drawer-body">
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
            <button
              class="admin-button material-copy"
              type="button"
              :disabled="copying || !item.prompt"
              @click="copyPrompt"
            >
              <IconCopy aria-hidden="true" />{{ copying ? '复制中…' : '复制提示词' }}
            </button>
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

      <footer class="admin-dialog-footer material-drawer-footer">
        <p class="material-note">
          {{
            item.status === 'published'
              ? '隐藏后将不在前台展示，可随时恢复。'
              : '恢复后将在前台素材库中展示。'
          }}
        </p>
        <button class="admin-button" type="button" :disabled="busy" @click="emit('toggle')">
          <component :is="item.status === 'published' ? IconEyeOff : IconEye" aria-hidden="true" />
          {{ busy ? '更新中…' : item.status === 'published' ? '隐藏素材' : '恢复展示' }}
        </button>
      </footer>
    </div>
  </dialog>
</template>

<style scoped>
/* 复用后台模态基础与 Token，布局仅作用于素材，不修改历史记录或渠道抽屉。 */
.admin-dialog.admin-material-drawer {
  inset: 0 0 0 auto;
  width: min(620px, 100vw);
  max-width: 100vw;
  height: 100dvh;
  max-height: 100dvh;
  margin: 0;
  border: 0;
  border-left: 1px solid var(--admin-line);
  border-radius: 0;
}
.admin-material-drawer .admin-dialog-layout {
  height: 100%;
  max-height: 100%;
  min-width: 0;
}
.material-drawer-heading {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  min-width: 0;
}
.material-drawer-heading h2 {
  font-size: 16px;
}
.material-drawer-header {
  padding: 16px 28px;
}
.material-drawer-body {
  display: flex;
  flex-direction: column;
  gap: 28px;
  min-width: 0;
  padding: 28px;
  scrollbar-gutter: stable;
}
/* 所有正文区块不收缩；滚动只发生在正文容器，避免长图与长提示词互相覆盖。 */
.material-drawer-body > * {
  flex: none;
  min-width: 0;
}
.material-eyebrow {
  color: var(--admin-accent);
  font-size: 12px;
  font-weight: 550;
}
.material-name {
  margin: 8px 0 0;
  font-size: 22px;
  line-height: 1.45;
  letter-spacing: -0.025em;
  overflow-wrap: anywhere;
}
.material-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 16px;
}
.material-tags span {
  max-width: 100%;
  padding: 4px 9px;
  border-radius: 5px;
  background: var(--admin-bg);
  color: var(--admin-muted);
  font-size: 11px;
  overflow-wrap: anywhere;
}
.material-section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  min-height: 32px;
  margin-bottom: 12px;
}
.material-section-heading h3 {
  font-size: 14px;
  font-weight: 600;
}
.material-section-heading > span,
.material-note {
  color: var(--admin-muted);
  font-size: 12px;
  line-height: 1.7;
}
.material-cover {
  display: grid;
  place-items: center;
  height: clamp(180px, 30dvh, 300px);
  overflow: hidden;
  border: 1px solid var(--admin-line);
  border-radius: var(--admin-radius);
  background: var(--admin-bg);
}
.material-cover img {
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: contain;
}
.material-cover-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  padding: 24px;
  color: var(--admin-muted);
  font-size: 12px;
}
.material-cover-empty :deep(svg) {
  width: 80px;
  height: 60px;
}
.material-prompt,
.material-provenance {
  padding-top: 24px;
  border-top: 1px solid var(--admin-line);
}
.material-copy {
  min-height: 32px;
  padding: 5px 9px;
  font-size: 12px;
}
.material-prompt > .markdown-content {
  font-size: 13px;
  line-height: 1.9;
}
.material-facts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px 24px;
  margin: 0;
  font-size: 13px;
}
.material-facts dt {
  margin-bottom: 6px;
  color: var(--admin-muted);
  font-size: 12px;
}
.material-facts dd {
  margin: 0;
  overflow-wrap: anywhere;
}
.material-source-link {
  grid-column: 1 / -1;
}
.material-source-link a {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--admin-accent);
  text-decoration: underline;
  text-underline-offset: 4px;
}
.material-drawer-footer {
  justify-content: space-between;
  padding: 16px 28px max(16px, env(safe-area-inset-bottom));
}
.material-drawer-footer .material-note {
  flex: 1 1 180px;
}
.material-drawer-footer .admin-button {
  flex: none;
}
@media (max-width: 620px) {
  .material-drawer-header,
  .material-drawer-footer {
    padding-inline: 20px;
  }
  .material-drawer-body {
    gap: 24px;
    padding: 24px 20px;
  }
  .material-name {
    font-size: 20px;
  }
}
</style>
