<script setup lang="ts">
/**
 * 姿势页以图库为默认入口；编辑器仅在新增、复制或编辑时创建。
 * 私人PNG和关节文档一起保存，页面切换不依赖内存中的假素材。
 */
import { computed, nextTick, ref, watch } from 'vue'
import { IconDownload, IconBookmark, IconArrowRight, IconArrowLeft } from '@tabler/icons-vue'
import { useStudio } from '../studio'
import PoseEditor from '../features/poses/PoseEditor.vue'
import PoseGallery from '../features/poses/PoseGallery.vue'
import LibraryDialog from '../features/library/components/LibraryDialog.vue'
import { usePoseActions } from '../features/poses/usePoseActions'
import { usePoseLibrary } from '../features/poses/usePoseLibrary'
import { createPoseState } from '../features/poses/poses'
import { exportPoseState } from '../features/poses/render'
import { editablePose, personalPoseExport } from '../features/poses/service'
import type { PersonalPose } from '../features/poses/service'
import type { PoseState } from '../features/poses/types'

const studio = useStudio()
const editor = ref<InstanceType<typeof PoseEditor>>()
const mode = ref<'gallery' | 'new' | 'edit' | 'copy'>('gallery')
const gallerySection = ref<'presets' | 'personal'>('presets')
const initialState = ref<PoseState>(createPoseState())
const editingId = ref<string>()
const galleryChoice = ref<PoseState | PersonalPose>()
const preparing = ref(false)
const notice = ref('')
const pageError = ref('')
const discard = ref(false)
const pageHeading = ref<HTMLElement>()
const { personal, loading, saving, error: libraryError, load, save } = usePoseLibrary()

/** 图库可直接导出预设或读取私有图片，无须为浏览图库挂载交互式编辑器。 */
const exporter = computed(() => ({
  async createFile() {
    if (mode.value !== 'gallery') {
      if (!editor.value) throw new Error('请等待姿势编辑器准备完成。')
      return editor.value.createFile()
    }
    const value = galleryChoice.value
    if (!value) throw new Error('请先选择一个姿势。')
    return 'url' in value ? personalPoseExport(value) : exportPoseState(value)
  },
}))
const { busy, error, action } = usePoseActions(exporter)
const operationBusy = computed(() => busy.value || saving.value || preparing.value)

function openEditor(kind: 'new' | 'edit' | 'copy', source?: PoseState, id?: string) {
  if (operationBusy.value) return
  const state = source ? (JSON.parse(JSON.stringify(source)) as PoseState) : createPoseState()
  state.name =
    kind === 'new' ? '未命名姿势' : kind === 'copy' ? `${state.name.slice(0, 74)} 副本` : state.name
  initialState.value = state
  editingId.value = kind === 'edit' ? id : undefined
  mode.value = kind
  error.value = ''
  libraryError.value = ''
  pageError.value = ''
  notice.value = ''
  window.scrollTo({ top: 0 })
  void nextTick(() => pageHeading.value?.focus())
}
function editPose(asset: PersonalPose) {
  const state = editablePose(asset)
  if (state) openEditor('edit', state, asset.id)
}
function returnToGallery() {
  if (operationBusy.value) return
  const snapshot = editor.value?.getSnapshot()
  if (snapshot && JSON.stringify(snapshot) !== JSON.stringify(initialState.value)) {
    discard.value = true
    return
  }
  closeEditor()
}
function closeEditor() {
  discard.value = false
  mode.value = 'gallery'
  pageError.value = ''
  error.value = ''
  window.scrollTo({ top: 0 })
}
async function useGalleryPose(value: PoseState | PersonalPose) {
  galleryChoice.value = value
  await action('use')
}
async function savePose() {
  if (operationBusy.value || !editor.value || !studio.requireAccount()) return
  const state = editor.value.getSnapshot()
  state.name = state.name.trim()
  if (!state.name) {
    pageError.value = '请为姿势填写一个名称。'
    return
  }
  const owner = studio.session.value.user?.username
  preparing.value = true
  pageError.value = ''
  notice.value = ''
  try {
    const result = await editor.value.createFile()
    if (owner !== studio.session.value.user?.username) return
    const saved = await save(result.file, state, editingId.value)
    if (!saved) return
    editingId.value = saved.id
    initialState.value = state
    mode.value = 'edit'
    gallerySection.value = 'personal'
    notice.value = '已保存到我的姿势，之后可以继续编辑或复制。'
  } catch (cause) {
    pageError.value = cause instanceof Error ? cause.message : '姿势保存失败，请重试。'
  } finally {
    preparing.value = false
  }
}
// 离开账号时销毁旧账号的编辑器和私人预览，不把旧文档带入另一个账号。
watch(
  () => studio.session.value.user?.username,
  () => {
    mode.value = 'gallery'
    editingId.value = undefined
    galleryChoice.value = undefined
    discard.value = false
    notice.value = ''
  },
)
</script>
<template>
  <section
    class="poses-page"
    :class="{ 'poses-page-editing': mode !== 'gallery' }"
    aria-label="姿势参考"
  >
    <template v-if="mode === 'gallery'">
      <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>
      <p v-if="notice" class="inline-message" role="status">{{ notice }}</p>
      <PoseGallery
        v-model:section="gallerySection"
        :personal="personal"
        :loading="loading"
        :error="libraryError"
        :logged-in="Boolean(studio.session.value.user)"
        :busy="operationBusy"
        @create="openEditor('new')"
        @edit="editPose"
        @copy="openEditor('copy', $event)"
        @use="useGalleryPose"
        @reload="load"
        @login="studio.requireAccount()"
      />
    </template>
    <template v-else>
      <header class="pose-edit-heading">
        <button
          class="button secondary"
          type="button"
          :disabled="operationBusy"
          @click="returnToGallery"
        >
          <IconArrowLeft />返回图库
        </button>
        <h1 ref="pageHeading" tabindex="-1">
          {{ mode === 'new' ? '新增姿势' : mode === 'copy' ? '复制姿势' : '编辑姿势' }}
        </h1>
        <span>调整关节与构图，保存为自己的动作</span>
      </header>
      <div class="pose-work-panel work-panel">
        <div class="pose-edit-body" :inert="operationBusy">
          <PoseEditor ref="editor" :initial-state="initialState" studio compact />
        </div>
        <footer class="pose-page-actions">
          <p v-if="error || pageError || libraryError" class="inline-message error" role="alert">
            {{ error || pageError || libraryError }}
          </p>
          <p v-else-if="notice" class="inline-message" role="status">{{ notice }}</p>
          <p v-else class="pose-action-note">当前视角即导出构图 · 姿势会作为独立参考图加入创作</p>
          <div class="pose-action-buttons">
            <button
              class="button secondary"
              type="button"
              :disabled="operationBusy"
              @click="action('download')"
            >
              <IconDownload />下载PNG
            </button>
            <button
              class="button primary"
              type="button"
              :disabled="operationBusy"
              @click="savePose"
            >
              <IconBookmark />{{
                preparing || saving ? '正在保存…' : editingId ? '保存修改' : '保存姿势'
              }}
            </button>
            <button
              class="button secondary"
              type="button"
              :disabled="operationBusy"
              @click="action('use')"
            >
              {{ busy ? '正在准备…' : '用于创作' }}<IconArrowRight />
            </button>
          </div>
        </footer>
      </div>
    </template>
    <LibraryDialog v-if="discard" title="离开姿势编辑？" @close="discard = false">
      <p class="pose-discard-note">当前修改还没有保存。返回图库后，这些修改会被丢弃。</p>
      <template #footer
        ><button class="button secondary" type="button" @click="discard = false">继续编辑</button
        ><button class="button primary" type="button" @click="closeEditor">
          丢弃修改并返回
        </button></template
      >
    </LibraryDialog>
  </section>
</template>
<style scoped>
.poses-page {
  padding-top: 24px;
  min-width: 0;
}
/* 高度由可用视口约束，底部动作不参与编辑正文滚动。 */
.poses-page-editing {
  display: flex;
  flex-direction: column;
  height: calc(100dvh - var(--header-height, 64px) - 12px);
  min-height: 0;
  padding-top: 14px;
}
.pose-edit-heading {
  display: flex;
  flex: none;
  align-items: center;
  gap: 14px;
  margin-bottom: 14px;
}
.pose-edit-heading h1 {
  font-size: 16px;
  font-weight: 600;
}
.pose-edit-heading > span {
  margin-left: auto;
  font-size: 10px;
  color: var(--muted);
}
.pose-edit-heading > .button {
  min-height: 34px;
  font-size: 11px;
}
.pose-work-panel {
  display: flex;
  flex: 1;
  min-height: 0;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
}
.pose-edit-body {
  display: flex;
  flex: 1;
  min-width: 0;
  min-height: 0;
  padding: 16px 18px;
  overflow: auto;
  container: pose-workspace / inline-size;
}
.pose-page-actions {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 18px;
  border-top: 1px solid var(--line);
  padding: 12px 18px max(12px, env(safe-area-inset-bottom));
  background: white;
}
.pose-page-actions > p {
  margin: 0;
  font-size: 10px;
  line-height: 1.7;
}
.pose-action-note {
  color: var(--muted);
  max-width: 330px;
}
.pose-page-actions > .inline-message {
  flex-basis: 100%;
  padding: 6px 10px;
}
.pose-action-buttons {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  gap: 8px;
  margin-left: auto;
}
.pose-action-buttons .button {
  min-height: 38px;
  font-size: 11px;
}
.pose-discard-note {
  padding: 26px;
  font-size: 13px;
  line-height: 1.8;
  color: var(--muted);
}
@media (max-width: 760px) {
  .pose-edit-heading {
    gap: 10px;
    margin-bottom: 10px;
  }
  .pose-edit-heading > span {
    display: none;
  }
  .pose-edit-body {
    padding: 12px;
  }
  .pose-page-actions {
    padding: 10px 12px max(10px, env(safe-area-inset-bottom));
    gap: 8px;
  }
  .pose-action-note {
    display: none;
  }
  .pose-action-buttons {
    width: 100%;
    gap: 6px;
  }
  .pose-action-buttons .button {
    flex: 1;
    gap: 5px;
    padding-inline: 8px;
    font-size: 10px;
    min-height: 42px;
  }
}
@media (max-width: 540px) {
  .poses-page {
    padding-top: 16px;
  }
  .poses-page-editing {
    padding-top: 10px;
  }
}
</style>
