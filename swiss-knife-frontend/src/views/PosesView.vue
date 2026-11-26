<script setup lang="ts">
import { useErrorToast, useInfoToast } from '../shared/useErrorToast'

/**
 * 姿势页以图库为默认入口；编辑器仅在新增、复制或编辑时创建。
 * 私人PNG和关节文档一起保存，页面切换不依赖内存中的假素材。
 */
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { IconDownload, IconBookmark, IconArrowRight, IconArrowLeft } from '@tabler/icons-vue'
import { useStudio } from '../studio'
import PoseGallery from '../features/poses/PoseGallery.vue'
import PosePhotoImport from '../features/poses/PosePhotoImport.vue'
import type { PosePhotoResult } from '../features/poses/PosePhotoImport.vue'
import LibraryDialog from '../features/library/components/LibraryDialog.vue'
import { usePoseActions } from '../features/poses/usePoseActions'
import { usePoseLibrary } from '../features/poses/usePoseLibrary'
import {
  applyPhotoToEditor,
  applyPresetToEditor,
  usePosePhotoReference,
} from '../features/poses/usePosePhotoReference'
import { cloneScene, createScene } from '../features/poses/sceneDocument'
import { exportSceneReference } from '../features/poses/render'
import { editableScene, personalPoseExport } from '../features/poses/service'
import type { PersonalPose } from '../features/poses/service'
import type { ScenePoseDocument } from '../features/poses/sceneTypes'

const PoseSceneEditor = defineAsyncComponent(() => import('../features/poses/PoseSceneEditor.vue'))
const studio = useStudio()
const editor = ref<InstanceType<typeof PoseSceneEditor>>()
const editorKey = ref(0)
const mode = ref<'gallery' | 'new' | 'edit' | 'copy'>('gallery')
const gallerySection = ref<'presets' | 'personal'>('presets')
const initialState = ref(createScene())
const editingId = ref<string>()
const galleryChoice = ref<ScenePoseDocument | PersonalPose>()
const preparing = ref(false)
const notice = ref('')
const pageError = ref('')
const discard = ref(false)
const photoOpen = ref(false)
const legacyReference = ref<File>()
const presetsOpen = ref(false)
const photoTarget = ref<string>()
const pageHeading = ref<HTMLElement>()
const { personal, loading, saving, error: libraryError, load, save, remove } = usePoseLibrary()
const { referenceImage, referenceNotes, clearPhotoReference, setPhotoReference } =
  usePosePhotoReference()

/** 图库可直接导出预设或读取私有图片，无须为浏览图库挂载交互式编辑器。 */
const exporter = computed(() => ({
  async createFile() {
    if (mode.value !== 'gallery') {
      if (!editor.value) throw new Error('请等待姿势编辑器准备完成。')
      return exportSceneReference(editor.value.getSnapshot())
    }
    const value = galleryChoice.value
    if (!value) throw new Error('请先选择一个姿势。')
    return 'url' in value ? personalPoseExport(value) : exportSceneReference(value)
  },
}))
const { busy, error, action } = usePoseActions(exporter)
const operationBusy = computed(() => busy.value || saving.value || preparing.value)

function openEditor(kind: 'new' | 'edit' | 'copy', source?: ScenePoseDocument, id?: string) {
  if (operationBusy.value) return
  clearPhotoReference()
  legacyReference.value = undefined
  const state = source ? cloneScene(source) : createScene()
  if (kind === 'copy') state.name = `${state.name.slice(0, 110)} 副本`
  initialState.value = state
  editorKey.value++
  editingId.value = kind === 'edit' ? id : undefined
  mode.value = kind
  error.value = ''
  libraryError.value = ''
  pageError.value = ''
  notice.value = ''
  window.scrollTo({ top: 0 })
  void nextTick(() => pageHeading.value?.focus())
}
async function editPose(asset: PersonalPose, selectedScene?: ScenePoseDocument) {
  if (operationBusy.value) return
  const state = selectedScene ?? editableScene(asset)
  if (state) {
    openEditor('edit', state, asset.id)
    return
  }

  const owner = studio.session.value.user?.username
  preparing.value = true
  try {
    const { file } = await personalPoseExport(asset)
    if (owner !== studio.session.value.user?.username) return
    preparing.value = false
    openEditor('copy', createScene(asset.name))
    legacyReference.value = file
    setPhotoReference(file, ['原图已载入。可手动摆姿，也可用「从图片提取」重建关节。'])
  } catch (cause) {
    pageError.value = cause instanceof Error ? cause.message : '无法读取这张姿势图片。'
  } finally {
    preparing.value = false
  }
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
  presetsOpen.value = false
  legacyReference.value = undefined
  clearPhotoReference()
  window.scrollTo({ top: 0 })
}
async function useGalleryPose(value: ScenePoseDocument | PersonalPose) {
  galleryChoice.value = value
  await action('use')
}
async function savePose(part?: ScenePoseDocument) {
  if (operationBusy.value || !editor.value || !studio.requireAccount()) return
  const state = part ? cloneScene(part) : editor.value.getSnapshot()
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
    const result = await exportSceneReference(state)
    if (owner !== studio.session.value.user?.username) return
    const saved = await save(result.file, state, part ? undefined : editingId.value)
    if (!saved) return
    if (!part) {
      editingId.value = saved.id
      initialState.value = state
      mode.value = 'edit'
    }
    gallerySection.value = 'personal'
    notice.value = '已保存到我的姿势。'
  } catch (cause) {
    pageError.value = cause instanceof Error ? cause.message : '姿势保存失败，请重试。'
  } finally {
    preparing.value = false
  }
}

function openPhoto() {
  const activeId = editor.value?.getActiveFigureId()
  photoTarget.value = editor.value
    ?.getSnapshot()
    .figures.find((figure) => figure.id === activeId && !figure.locked)?.name
  photoOpen.value = true
}

function applyPreset(scene: ScenePoseDocument) {
  if (!editor.value) return
  try {
    if (applyPresetToEditor(editor.value, scene)) presetsOpen.value = false
  } catch (cause) {
    pageError.value = cause instanceof Error ? cause.message : '姿势应用失败，请重试。'
  }
}

function loadPreset(value: ScenePoseDocument | PersonalPose) {
  const scene = 'url' in value ? editableScene(value) : value
  if (scene) applyPreset(scene)
  else pageError.value = '这条历史素材只有参考图，请回到图库直接使用。'
}

async function photoFromPresets() {
  presetsOpen.value = false
  await nextTick()
  openPhoto()
}

function usePhoto(result: PosePhotoResult) {
  try {
    if (mode.value === 'gallery') openEditor('new', result.scene)
    else if (!editor.value || !applyPhotoToEditor(editor.value, result)) return
    setPhotoReference(result.image, result.notes)
    legacyReference.value = undefined
    photoOpen.value = false
  } catch (cause) {
    pageError.value = cause instanceof Error ? cause.message : '姿势应用失败，请重试。'
  }
}
// 离开账号时销毁旧账号的编辑器和私人预览，不把旧文档带入另一个账号。
watch(
  () => studio.session.value.user?.username,
  (_, previous) => {
    if (!previous) return
    mode.value = 'gallery'
    editingId.value = undefined
    galleryChoice.value = undefined
    discard.value = false
    photoOpen.value = false
    presetsOpen.value = false
    legacyReference.value = undefined
    clearPhotoReference()
    notice.value = ''
  },
)

useErrorToast(error)
useErrorToast(pageError)
useErrorToast(libraryError)
useInfoToast(notice)
</script>
<template>
  <section
    class="poses-page"
    :class="{ 'poses-page-editing': mode !== 'gallery' }"
    aria-label="姿势参考"
  >
    <PoseGallery
      v-show="mode === 'gallery'"
      v-model:section="gallerySection"
      :personal="personal"
      :loading="loading"
      :error="libraryError"
      :logged-in="Boolean(studio.session.value.user)"
      :busy="operationBusy"
      :delete-pose="remove"
      @create="openEditor('new')"
      @photo="openPhoto"
      @edit="editPose"
      @copy="openEditor('copy', $event)"
      @use="useGalleryPose"
      @reload="load"
      @login="studio.requireAccount()"
    />
    <template v-if="mode !== 'gallery'">
      <header class="pose-edit-heading">
        <button
          class="button secondary"
          type="button"
          :disabled="operationBusy"
          @click="returnToGallery"
        >
          <IconArrowLeft />返回图库
        </button>
        <h1 class="sr-only" ref="pageHeading" tabindex="-1">
          {{ mode === 'new' ? '新增姿势' : mode === 'copy' ? '复制姿势' : '编辑姿势' }}
        </h1>
      </header>
      <div class="pose-work-panel work-panel">
        <div class="pose-edit-body" :inert="operationBusy">
          <PoseSceneEditor
            ref="editor"
            :key="editorKey"
            :initial-scene="initialState"
            :busy="operationBusy"
            :reference-image="referenceImage"
            :reference-notes="referenceNotes"
            @photo="openPhoto"
            @browse="presetsOpen = true"
            @save-part="savePose"
          />
        </div>
        <footer class="pose-page-actions">
          <p class="pose-action-note">按当前视角导出 PNG</p>
          <div class="pose-action-buttons">
            <button
              class="button secondary"
              type="button"
              :disabled="operationBusy || !editor"
              @click="action('download')"
            >
              <IconDownload />下载PNG
            </button>
            <button
              class="button primary"
              type="button"
              :disabled="operationBusy || !editor"
              @click="savePose()"
            >
              <IconBookmark />{{
                preparing || saving ? '正在保存…' : editingId ? '保存修改' : '保存姿势'
              }}
            </button>
            <button
              class="button secondary"
              type="button"
              :disabled="operationBusy || !editor"
              @click="action('use')"
            >
              {{ busy ? '正在准备…' : '用于创作' }}<IconArrowRight />
            </button>
          </div>
        </footer>
      </div>
    </template>
    <LibraryDialog v-if="presetsOpen" title="从姿势图库选择" wide @close="presetsOpen = false">
      <PoseGallery
        v-model:section="gallerySection"
        :personal="personal"
        :loading="loading"
        :error="libraryError"
        :logged-in="Boolean(studio.session.value.user)"
        :busy="operationBusy"
        compact
        allow-apply
        @create="presetsOpen = false"
        @photo="photoFromPresets"
        @copy="loadPreset"
        @edit="(asset, scene) => loadPreset(scene ?? asset)"
        @apply="applyPreset"
        @use="loadPreset"
        @reload="load"
        @login="studio.requireAccount()"
      />
    </LibraryDialog>
    <PosePhotoImport
      v-if="photoOpen"
      :existing="mode !== 'gallery'"
      :figure-name="photoTarget"
      :initial-image="legacyReference"
      @close="photoOpen = false"
      @apply="usePhoto"
    />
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
  padding-top: 32px;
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
  font-size: 24px;
  font-weight: 600;
}
.pose-edit-heading > .button {
  min-height: 34px;
  font-size: 13px;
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
  font-size: 12px;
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
  font-size: 13px;
}
.pose-discard-note {
  padding: 26px;
  font-size: 14px;
  line-height: 1.8;
  color: var(--muted);
}
@media (max-width: 760px) {
  .pose-edit-heading {
    gap: 10px;
    margin-bottom: 10px;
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
    font-size: 12px;
    min-height: 42px;
  }
}
@media (max-width: 540px) {
  .poses-page {
    padding-top: 22px;
  }
  .poses-page-editing {
    padding-top: 10px;
  }
}
</style>
