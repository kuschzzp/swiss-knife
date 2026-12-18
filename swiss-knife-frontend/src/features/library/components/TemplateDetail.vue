<script setup lang="ts">
import { useErrorToast, useInfoToast } from '../../../shared/useErrorToast'

/** 默认套用所示案例的完整原稿；模板变体另列，不要求用户提前填写参数。 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  IconCopy,
  IconDownload,
  IconExternalLink,
  IconInfoCircle,
  IconPencil,
  IconPhotoPlus,
} from '@tabler/icons-vue'
import { useStudio } from '../../../studio'
import { toastSuccess } from '../../../shared/toasts'
import { MAX_PROMPT_LENGTH } from '../../../domain/prompt'
import { promptSegments, safeSourceUrl } from '../template'
import type { ApplyMode, LibraryItem, TemplateValues } from '../types'
import LibraryCoverPlaceholder from './LibraryCoverPlaceholder.vue'
import ImageViewer from '../../../components/ImageViewer.vue'
const props = withDefaults(defineProps<{ item: LibraryItem; busy?: boolean }>(), { busy: false })
const emit = defineEmits<{ apply: [item: LibraryItem, values: TemplateValues, mode: ApplyMode] }>()
const studio = useStudio()
const referenceBusy = ref<number | null>(null)
const imageFailed = ref(false)
const preview = ref<string | null>(null)
const previewUrls = ref<string[]>([])
function viewImage(url: string, urls: string[]) {
  preview.value = url
  previewUrls.value = urls
}
const colorHelp = ref<HTMLDetailsElement>()
const colorHelpPosition = ref({ left: '0px', top: '0px' })
const error = ref(''),
  notice = ref(''),
  editing = ref(false),
  edited = ref<string | null>(null),
  imageIndex = ref(0)
watch(
  () => props.item,
  () => {
    error.value = ''
    notice.value = ''
    editing.value = false
    edited.value = null
    imageIndex.value = 0
    imageFailed.value = false
    preview.value = null
    if (colorHelp.value) colorHelp.value.open = false
  },
  { immediate: true },
)
const original = computed(() => props.item.prompt)
const prompt = computed(() => edited.value ?? original.value)
const segments = computed(() => promptSegments(prompt.value))
const hasParameters = computed(() => segments.value.some((segment) => segment.kind !== 'text'))
// 前端再过滤结果图；服务端详情与下载也使用相同边界，不把封面伪装成输入图。
const originalReferences = computed(() => {
  const results = new Set([
    props.item.cover_url,
    ...(props.item.images || [])
      .filter((image) => image.role === 'result')
      .map((image) => image.url),
  ])
  return (props.item.reference_images || [])
    .map((image, index) => ({ image, index }))
    .filter(
      ({ image }) =>
        props.item.requires_reference && image.role !== 'result' && !results.has(image.url),
    )
})
const needsReference = computed(() => props.item.requires_reference)
const source = computed(() => safeSourceUrl(props.item.source_url))
const author = computed(() => props.item.author)
const images = computed(() => props.item.images || [])
const activeImage = computed(() => images.value[imageIndex.value] || images.value[0])
watch(activeImage, () => {
  imageFailed.value = false
})
/** 参考图在用户点击后才通过本站获取，失败不影响原有草稿与参考图。 */
async function addReference(index: number) {
  if (referenceBusy.value !== null || props.busy || !studio.requireAccount()) return
  referenceBusy.value = index
  error.value = ''
  try {
    await studio.addCatalogReference(props.item, index)
    toastSuccess('已添加到创作台参考图。')
  } catch (cause) {
    studio.handleUnauthorized(cause)
    error.value = cause instanceof Error ? cause.message : '参考图添加失败。'
  } finally {
    referenceBusy.value = null
  }
}
/** 把颜色说明收在标题帮助中；鼠标外点与 Escape 均可收起，不占用原文阅读区域。 */
function closeColorHelp(event?: Event) {
  const help = colorHelp.value
  if (help && (!event || !(event.target instanceof Node) || !help.contains(event.target)))
    help.open = false
}
/** 依据弹窗可读区决定向上或向下展开，避免短屏固定底栏挡住说明。 */
function positionColorHelp() {
  const help = colorHelp.value
  if (!help?.open) return
  const note = help.querySelector<HTMLElement>('[role="note"]')
  const anchor = help.querySelector('summary')?.getBoundingClientRect()
  if (!note || !anchor) return
  const dialog = help.closest('.el-dialog')
  const upper =
    (dialog?.querySelector('.el-dialog__header')?.getBoundingClientRect().bottom ?? 0) + 8
  const lower =
    (dialog?.querySelector('.el-dialog__footer')?.getBoundingClientRect().top ??
      window.innerHeight) - 8
  const top =
    anchor.bottom + 6 + note.offsetHeight <= lower
      ? anchor.bottom + 6
      : anchor.top - note.offsetHeight - 6
  colorHelpPosition.value = {
    left: `${Math.max(16, Math.min(anchor.left - 60, window.innerWidth - note.offsetWidth - 16))}px`,
    top: `${Math.max(upper, Math.min(top, lower - note.offsetHeight))}px`,
  }
}
function closeColorHelpOnEscape(event: KeyboardEvent) {
  if (!colorHelp.value?.open) return
  // 先关闭局部帮助；阻止原生dialog把同一次Escape解释为关闭整个素材详情。
  event.preventDefault()
  event.stopPropagation()
  closeColorHelp()
}
onMounted(() => {
  document.addEventListener('pointerdown', closeColorHelp)
  document.addEventListener('scroll', closeColorHelp, true)
  window.addEventListener('resize', closeColorHelp)
})
onUnmounted(() => {
  document.removeEventListener('pointerdown', closeColorHelp)
  document.removeEventListener('scroll', closeColorHelp, true)
  window.removeEventListener('resize', closeColorHelp)
})
function editPrompt() {
  edited.value = prompt.value
  editing.value = true
}
function revertPrompt() {
  edited.value = null
  editing.value = false
  error.value = ''
}
async function copyPrompt(originalText = false) {
  const text = originalText ? original.value : prompt.value
  try {
    await navigator.clipboard.writeText(text)
    notice.value = originalText ? '来源原文已完整复制。' : '提示词已完整复制。'
  } catch {
    editing.value = true
    edited.value = text
    notice.value = '浏览器未允许复制，请在编辑框中选择并复制。'
  }
}
/** 占位符按原文带入工作台，不提前填表，不截断长文，也不递归解释用户文本。 */
function apply(mode: ApplyMode) {
  error.value = ''
  if (!prompt.value.trim()) {
    error.value = '提示词不能为空。'
    return
  }
  if (prompt.value.length > MAX_PROMPT_LENGTH) {
    error.value = `提示词超过${MAX_PROMPT_LENGTH}字符，原文已完整保留，请编辑后再使用。`
    return
  }
  emit(
    'apply',
    { ...props.item, prompt: prompt.value, fields: [], requires_reference: needsReference.value },
    {},
    mode,
  )
}
defineExpose({ apply })

useErrorToast(error)
useInfoToast(notice)
</script>
<template>
  <section class="library-detail">
    <aside class="library-detail-gallery">
      <ElButton
        link
        v-if="(activeImage || item.cover_url) && !imageFailed"
        class="studio-action library-main-image"
        aria-label="查看案例原图"
        @click="
          viewImage(
            activeImage?.url || item.cover_url!,
            images.length ? images.map((image) => image.url) : [item.cover_url!],
          )
        "
        ><img
          :src="activeImage?.url || item.cover_url || undefined"
          :alt="`${item.title}案例原图`"
          referrerpolicy="no-referrer"
          @error="imageFailed = true"
      /></ElButton>
      <div v-else class="library-image-unavailable">
        <LibraryCoverPlaceholder />
        <p>原来源图片不可用，完整提示词仍可使用。</p>
      </div>
      <div v-if="images.length > 1" class="library-image-thumbs" aria-label="案例图片">
        <ElButton
          link
          class="studio-action"
          v-for="(image, index) in images"
          :key="image.url"
          :aria-label="`查看第${index + 1}张案例图片`"
          :aria-pressed="imageIndex === index"
          @click="imageIndex = index"
        >
          <img :src="image.thumbnail_url" alt="" />
        </ElButton>
      </div>
      <div class="library-image-actions">
        <span>来源案例原图</span
        ><a v-if="activeImage" :href="activeImage.url" class="text-button" download
          ><IconDownload />下载原图</a
        >
      </div>
      <div v-if="originalReferences.length" class="library-reference-images">
        <h4><IconPhotoPlus />原案例参考图</h4>
        <div>
          <div
            v-for="{ image, index } in originalReferences"
            :key="image.url"
            class="library-reference-card"
          >
            <ElButton
              link
              class="studio-action library-reference-preview"
              aria-label="放大查看原案例参考图"
              @click="
                viewImage(
                  image.url,
                  originalReferences.map(({ image }) => image.url),
                )
              "
              ><img
                :src="image.thumbnail_url || image.url"
                alt="原案例参考图片"
                loading="lazy"
                referrerpolicy="no-referrer"
            /></ElButton>
            <ElButton
              link
              class="list-action"
              :disabled="busy || referenceBusy !== null"
              @click="addReference(index)"
            >
              {{ referenceBusy === index ? '添加中…' : '添加参考图' }}
            </ElButton>
          </div>
        </div>
      </div>
    </aside>
    <div class="library-detail-content">
      <header class="library-detail-intro">
        <span class="library-detail-category">{{ item.category }} · {{ item.source_name }}</span>
        <h3>{{ item.title }}</h3>
        <div class="library-detail-tags">
          <span v-for="tag in item.tags.slice(0, 8)" :key="tag">{{ tag }}</span><span
            v-if="needsReference"
            ><IconPhotoPlus />建议使用参考图</span
          >
        </div>
      </header>
      <div class="library-template-form">
        <p v-if="needsReference" class="library-reference-note">
          <IconPhotoPlus :size="14" />建议参考图，也可以不上传、直接使用提示词
        </p>
        <section class="library-prompt-preview">
          <div class="library-prompt-heading">
            <div class="library-prompt-title">
              <h4>{{ editing ? '编辑文稿' : '案例原文' }}</h4>
              <details
                v-if="hasParameters"
                ref="colorHelp"
                class="library-color-help"
                @keydown.esc="closeColorHelpOnEscape"
                @toggle="positionColorHelp"
              >
                <summary aria-label="查看提示词颜色说明"><IconInfoCircle /></summary>
                <div class="library-color-help-content" :style="colorHelpPosition" role="note">
                  <p><mark>蓝色</mark> 可替换文字</p>
                  <p><mark class="reference">橙色</mark> 参考图参数</p>
                </div>
              </details>
            </div>
            <ElButton
              link
              class="studio-action text-button"
              aria-label="复制来源原文"
              @click="copyPrompt(true)"
            >
              <IconCopy />复制原文
            </ElButton>
          </div>
          <ElInput
            type="textarea"
            v-if="editing"
            :model-value="edited ?? ''"
            class="library-prompt-input"
            :rows="12"
            aria-label="编辑套用提示词"
            @update:model-value="edited = $event"
          />
          <pre
            v-else
            class="library-prompt-text"
          ><template v-for="(segment, index) in segments" :key="index"><span v-if="segment.kind === 'text'">{{ segment.text }}</span><mark v-else :class="{ reference: segment.kind === 'reference' }">{{ segment.text }}</mark></template></pre>
          <div class="library-prompt-footer">
            <span :class="{ overlong: prompt.length > MAX_PROMPT_LENGTH }"
              >{{ prompt.length }} 字符</span
            >
            <div class="library-prompt-heading">
              <ElButton link v-if="editing" class="studio-action text-button" @click="copyPrompt()">
                <IconCopy />复制当前文稿
              </ElButton>
              <ElButton link v-if="!editing" class="studio-action text-button" @click="editPrompt">
                <IconPencil />编辑文稿
              </ElButton>
              <ElButton link v-else class="studio-action text-button" @click="revertPrompt">
                还原原文
              </ElButton>
            </div>
          </div>
        </section>
        <div class="library-attribution">
          <span>{{ author || item.source_name }}</span><a
            v-if="source"
            :href="source"
            target="_blank"
            rel="noopener noreferrer"
            >查看来源<IconExternalLink /></a
          ><small v-if="item.license">{{ item.license }}</small>
        </div>
      </div>
    </div>
  </section>
  <ImageViewer
    :url="preview"
    :urls="previewUrls"
    label="案例图片"
    open-in-new-tab
    @switch="preview = $event"
    @close="preview = null"
  />
</template>
<style scoped>
.library-detail {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  gap: 26px;
  padding: 24px;
  min-width: 0;
}
.library-detail-gallery {
  min-width: 0;
  align-self: start;
}
.library-main-image {
  display: grid;
  place-items: center;
  min-height: 230px;
  max-height: 65dvh;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #f5f6f8;
  cursor: zoom-in;
  width: 100%;
  height: auto;
  padding: 0;
}
.library-main-image img {
  display: block;
  width: 100%;
  height: auto;
  max-height: calc(65dvh - 2px);
  object-fit: contain;
}
.library-image-unavailable {
  display: grid;
  place-items: center;
  justify-items: center;
  gap: 14px;
  min-height: 250px;
  padding: 24px;
  border: 1px dashed var(--line);
  border-radius: 12px;
  color: var(--muted);
  font-size: 14px;
  text-align: center;
}
.library-image-unavailable p {
  margin: 0;
}
.library-image-actions {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  color: var(--muted);
  font-size: 12px;
}
.library-image-actions .text-button {
  font-size: 12px;
}
.library-image-thumbs {
  display: flex;
  gap: 8px;
  margin-top: 10px;
  overflow: auto;
}
.library-image-thumbs button {
  flex: 0 0 66px;
  height: 66px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #fff;
}
.library-image-thumbs button[aria-pressed='true'] {
  border-color: var(--blue);
  box-shadow: 0 0 0 1px var(--blue);
}
.library-image-thumbs img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.library-reference-images {
  margin-top: 24px;
}
.library-reference-images h4 {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  color: var(--muted);
}
.library-reference-images > div {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 10px;
}
.library-reference-card {
  display: grid;
  gap: 8px;
  width: 110px;
}
.library-reference-preview {
  display: grid;
  gap: 6px;
  width: 110px;
  height: auto;
  padding: 0;
  cursor: zoom-in;
}
.library-reference-images img {
  width: 110px;
  height: 100px;
  object-fit: contain;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
}
.library-reference-images span {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--blue);
}
.library-reference-images svg {
  width: 12px;
  height: 12px;
}
.library-detail-content {
  min-width: 0;
}
.library-detail-intro {
  display: grid;
  gap: 12px;
}
.library-detail-category {
  font-size: 12px;
  color: var(--blue);
}
.library-detail-intro h3 {
  font-size: 24px;
  line-height: 1.45;
  letter-spacing: -0.02em;
}
.library-detail-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.library-detail-tags span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 6px;
  border-radius: 5px;
  background: #f1f3f3;
  color: var(--muted);
  font-size: 11px;
}
.library-detail-tags svg {
  width: 11px;
  height: 11px;
}
.library-template-form {
  display: grid;
  gap: 20px;
  margin-top: 22px;
}
.library-template-form h4 {
  font-size: 14px;
}
.library-prompt-preview {
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: #f7f8f8;
}
.library-prompt-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
}
.library-prompt-heading > div {
  display: flex;
  align-items: center;
  gap: 12px;
}
.library-prompt-heading .text-button {
  font-size: 12px;
}
.library-prompt-heading .library-prompt-title {
  gap: 6px;
}
.library-color-help {
  position: relative;
}
.library-color-help summary {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 7px;
  color: var(--muted);
  cursor: pointer;
  list-style: none;
}
.library-color-help summary::-webkit-details-marker {
  display: none;
}
.library-color-help summary svg {
  width: 16px;
  height: 16px;
}
.library-color-help summary:hover,
.library-color-help[open] summary {
  background: var(--blue-tint);
  color: var(--blue);
}
.library-color-help summary:focus-visible {
  outline: 2px solid var(--focus-ring);
  outline-offset: 2px;
}
.library-color-help-content {
  position: fixed;
  z-index: 3;
  width: min(260px, 65vw);
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #fff;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.7;
  box-shadow: 0 8px 28px rgb(17 23 25 / 8%);
}
.library-color-help-content p {
  margin: 0;
}
.library-color-help-content p + p {
  margin-top: 6px;
}
.library-prompt-text {
  font-size: 14px;
  line-height: 1.9;
  color: #46565b;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-family: inherit;
  margin: 0;
}
.library-prompt-editor {
  width: 100%;
  padding: 10px 11px;
  border: 1px solid var(--line);
  border-radius: 9px;
  color: var(--ink);
  font: inherit;
  font-size: 14px;
  line-height: 1.7;
  resize: vertical;
  min-height: 240px;
  max-height: 480px;
  background: #fff;
}
.library-prompt-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  color: var(--muted);
  font-size: 11px;
}
.library-prompt-footer .text-button {
  font-size: 12px;
}
.library-prompt-footer .overlong {
  color: #b46435;
}
.library-attribution {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px 12px;
  overflow-wrap: anywhere;
  font-size: 12px;
  color: var(--muted);
}
.library-attribution a {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--blue);
}
.library-attribution svg {
  width: 11px;
  height: 11px;
}
.library-attribution small {
  flex-basis: 100%;
  font-size: 11px;
}
.library-feedback {
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.7;
  color: #2f796b;
  background: #edf9f5;
}
.library-feedback.error {
  color: #aa3a51;
  background: #fff4f5;
}
@media (max-width: 760px) {
  .library-detail {
    grid-template-columns: minmax(0, 1fr);
    padding: 18px;
    gap: 22px;
  }
  .library-main-image {
    max-height: 50dvh;
  }
  .library-main-image img {
    max-height: calc(50dvh - 2px);
  }
  .library-main-image {
    min-height: 160px;
  }
  .library-detail-intro h3 {
    font-size: 20px;
  }
}
@media (max-width: 540px) {
  .library-detail {
    padding: 16px;
  }
  .library-prompt-editor {
    font-size: 16px;
  }
}

.library-reference-note {
  font-size: 13px;
  line-height: 1.8;
  color: var(--muted);
}
.library-prompt-text mark,
.library-color-help mark {
  padding: 1px 3px;
  border-radius: 3px;
  color: #275565;
  background: #eaf0f0;
  box-decoration-break: clone;
}
.library-prompt-text mark.reference,
.library-color-help mark.reference {
  color: #844c16;
  background: #fff0d5;
}
.library-reference-note {
  color: #844c16;
}
</style>
