<script setup lang="ts">
import { useErrorToast, useInfoToast } from '../../shared/useErrorToast'

/** 工作台姿势选择弹窗；导出为一张独立参考图，统一工作台负责追加和数量校验。 */
import { defineAsyncComponent, ref, shallowRef, watch } from 'vue'
import { IconArrowLeft, IconBookmark, IconMaximize, IconMinimize } from '@tabler/icons-vue'
import { useStudio } from '../../studio'
import LibraryDialog from '../library/components/LibraryDialog.vue'
import PoseGallery from './PoseGallery.vue'
import PosePhotoImport from './PosePhotoImport.vue'
import type { PosePhotoResult } from './PosePhotoImport.vue'
import { cloneScene, createScene } from './sceneDocument'
import type { ScenePoseDocument } from './sceneTypes'
import { editableScene, personalPoseExport } from './service'
import type { PersonalPose } from './service'
import { exportSceneReference } from './render'
import { usePoseLibrary } from './usePoseLibrary'
import {
  applyPhotoToEditor,
  applyPresetToEditor,
  usePosePhotoReference,
} from './usePosePhotoReference'

const PoseSceneEditor = defineAsyncComponent(() => import('./PoseSceneEditor.vue'))
const feedbackProps = defineProps<{ hasReference?: boolean; externalError?: string }>()
const emit = defineEmits<{ select: [file: File, description: string]; close: [] }>()
const studio = useStudio()
const editor = ref<InstanceType<typeof PoseSceneEditor>>()
const busy = ref(false)
const error = ref('')
const notice = ref('')
const fullscreen = ref(false)
const tab = ref<'gallery' | 'editor'>('gallery')
const section = ref<'presets' | 'personal'>('presets')
const initialScene = shallowRef<ScenePoseDocument>()
const editorKey = ref(0)
const assetId = ref<string>()
const photoOpen = ref(false)
const legacyReference = ref<File>()
const photoTarget = ref<string>()
const { personal, loading, error: libraryError, load, save, remove } = usePoseLibrary()
const { referenceImage, referenceNotes, clearPhotoReference, setPhotoReference } =
  usePosePhotoReference()

function openScene(source?: ScenePoseDocument, id?: string) {
  clearPhotoReference()
  legacyReference.value = undefined
  initialScene.value = source ? cloneScene(source) : createScene()
  editorKey.value++
  assetId.value = id
  tab.value = 'editor'
}

async function editScene(asset: PersonalPose, selectedScene?: ScenePoseDocument) {
  if (busy.value) return
  const scene = selectedScene ?? editableScene(asset)
  if (scene) {
    openScene(scene, asset.id)
    return
  }

  const owner = studio.session.value.user?.username
  busy.value = true
  try {
    const { file } = await personalPoseExport(asset)
    if (owner !== studio.session.value.user?.username) return
    openScene(createScene(`${asset.name.slice(0, 110)} 副本`))
    legacyReference.value = file
    setPhotoReference(file, ['原图已载入。可手动摆姿，也可用「从图片提取」重建关节。'])
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '无法读取这张姿势图片。'
  } finally {
    busy.value = false
  }
}

/** 不隐式持久化姿势文件或消耗生成额度，选择事件签名保持向后兼容。 */
async function apply(source?: ScenePoseDocument | PersonalPose) {
  if (busy.value) return
  const scene = source ?? editor.value?.getSnapshot()
  if (!scene) return
  const owner = studio.session.value.user?.username
  busy.value = true
  error.value = ''
  try {
    const value = await ('url' in scene ? personalPoseExport(scene) : exportSceneReference(scene))
    if (owner === studio.session.value.user?.username) emit('select', value.file, value.description)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '参考图准备失败，请重试。'
  } finally {
    busy.value = false
  }
}

async function saveScene(part?: ScenePoseDocument) {
  if (busy.value || !editor.value || !studio.requireAccount()) return
  const owner = studio.session.value.user?.username
  busy.value = true
  error.value = ''
  try {
    const scene = part ? cloneScene(part) : editor.value.getSnapshot()
    scene.name = scene.name.trim()
    if (!scene.name) throw new Error('请先填写姿势名称。')
    const { file } = await exportSceneReference(scene)
    if (owner !== studio.session.value.user?.username) return
    const saved = await save(file, scene, part ? undefined : assetId.value)
    if (!saved) return
    if (!part) assetId.value = saved.id
    notice.value = '已保存到我的姿势。'
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '姿势保存失败，请重试。'
  } finally {
    busy.value = false
  }
}

async function deletePose(id: string) {
  const removed = await remove(id)
  if (removed && assetId.value === id) assetId.value = undefined
  return removed
}

function applyPreset(scene: ScenePoseDocument) {
  if (!editor.value) return
  try {
    if (applyPresetToEditor(editor.value, scene)) tab.value = 'editor'
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '姿势应用失败，请重试。'
  }
}

function openPhoto() {
  const activeId = editor.value?.getActiveFigureId()
  photoTarget.value = editor.value
    ?.getSnapshot()
    .figures.find((figure) => figure.id === activeId && !figure.locked)?.name
  photoOpen.value = true
}

function usePhoto(result: PosePhotoResult) {
  try {
    if (tab.value === 'editor' && editor.value) {
      if (!applyPhotoToEditor(editor.value, result)) return
    } else openScene(result.scene)
    setPhotoReference(result.image, result.notes)
    legacyReference.value = undefined
    photoOpen.value = false
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '姿势应用失败，请重试。'
  }
}

useErrorToast(error)
useErrorToast(libraryError)
useErrorToast(() => feedbackProps.externalError)
useInfoToast(notice)

watch(
  () => studio.session.value.user?.username,
  (_, previous) => {
    if (!previous) return
    initialScene.value = undefined
    assetId.value = undefined
    tab.value = 'gallery'
    section.value = 'presets'
    photoOpen.value = false
    legacyReference.value = undefined
    clearPhotoReference()
  },
)
</script>
<template>
  <LibraryDialog
    class="pose-picker-dialog"
    title="为人物选择姿势"
    wide
    :fullscreen="fullscreen"
    :busy="busy"
    @close="emit('close')"
  >
    <template #header-actions>
      <button
        v-if="initialScene"
        class="button secondary pose-expand-button"
        type="button"
        :disabled="busy"
        @click="tab = tab === 'editor' ? 'gallery' : 'editor'"
      >
        <IconArrowLeft v-if="tab === 'editor'" />{{ tab === 'editor' ? '姿势图库' : '返回编辑' }}
      </button>
      <button
        class="button secondary pose-expand-button"
        type="button"
        :aria-pressed="fullscreen"
        :disabled="busy"
        @click="fullscreen = !fullscreen"
      >
        <IconMinimize v-if="fullscreen" /><IconMaximize v-else />
        {{ fullscreen ? '还原窗口' : '放大编辑' }}
      </button>
    </template>
    <PoseGallery
      v-show="tab === 'gallery'"
      v-model:section="section"
      :personal="personal"
      :loading="loading"
      :error="libraryError"
      :logged-in="Boolean(studio.session.value.user)"
      :busy="busy"
      :allow-apply="Boolean(initialScene)"
      :delete-pose="deletePose"
      compact
      @create="openScene()"
      @photo="openPhoto"
      @copy="openScene"
      @edit="editScene"
      @apply="applyPreset"
      @use="apply"
      @reload="load"
      @login="studio.requireAccount()"
    />
    <div v-if="initialScene" v-show="tab === 'editor'" class="pose-picker">
      <PoseSceneEditor
        ref="editor"
        :key="editorKey"
        :initial-scene="initialScene"
        :busy="busy"
        :reference-image="referenceImage"
        :reference-notes="referenceNotes"
        compact
        @browse="tab = 'gallery'"
        @photo="openPhoto"
        @save-part="saveScene"
      />
    </div>
    <template #footer>
      <div class="pose-picker-footer">
        <div class="pose-picker-actions">
          <span class="pose-picker-note">追加为姿势参考，保留其他参考图</span>
          <button class="button secondary" type="button" :disabled="busy" @click="emit('close')">
            取消
          </button>
          <button
            v-if="tab === 'editor'"
            class="button secondary"
            type="button"
            :disabled="busy || !editor"
            @click="saveScene()"
          >
            <IconBookmark />保存姿势
          </button>
          <button
            v-if="tab === 'editor'"
            class="button primary"
            type="button"
            :disabled="busy || !editor"
            @click="apply()"
          >
            {{ busy ? '正在准备参考图…' : '将姿势用于创作' }}
          </button>
        </div>
      </div>
    </template>
  </LibraryDialog>
  <PosePhotoImport
    v-if="photoOpen"
    :existing="tab === 'editor'"
    :figure-name="photoTarget"
    :initial-image="legacyReference"
    @close="photoOpen = false"
    @apply="usePhoto"
  />
</template>
<style scoped>
/* 弹窗只负责分配可用高度，画布和侧栏各自在工作区内响应尺寸变化。 */
.pose-picker-dialog:not(.library-dialog-fullscreen) {
  height: min(900px, calc(100dvh - 32px));
}
.pose-picker-dialog :deep(.library-dialog-content) {
  display: flex;
  flex: 1;
  overflow: auto;
}
.pose-picker-dialog :deep(.library-dialog-footer) {
  display: block;
  padding: 0;
}
.pose-picker {
  display: flex;
  flex: 1;
  min-width: 0;
  min-height: 0;
  padding: 18px 20px;
  container: pose-workspace / inline-size;
}
.pose-expand-button {
  min-height: 34px;
  padding: 6px 10px;
  font-size: 13px;
  white-space: nowrap;
}
.pose-expand-button svg {
  width: 16px;
  height: 16px;
}
.pose-picker-footer {
  display: grid;
  gap: 10px;
  padding: 14px 20px max(14px, env(safe-area-inset-bottom));
}
.pose-picker-footer .inline-message {
  margin: 0;
}
.pose-picker-confirm {
  font-size: 14px;
  line-height: 1.7;
  color: var(--muted);
}
.pose-picker-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}
.pose-picker-note {
  margin-right: auto;
  font-size: 13px;
  color: var(--muted);
}
@media (max-width: 620px) {
  .pose-picker-dialog:not(.library-dialog-fullscreen) {
    height: calc(100dvh - 16px);
  }
  .pose-picker {
    padding: 10px;
  }
  .pose-picker-footer {
    gap: 8px;
    padding: 10px 12px max(10px, env(safe-area-inset-bottom));
  }
  .pose-picker-actions .button {
    min-height: 40px;
    font-size: 14px;
  }
  .pose-picker-note {
    display: none;
  }
  .pose-picker-actions .primary {
    flex: 1;
  }
  .pose-expand-button {
    font-size: 12px;
    padding-inline: 7px;
  }
}
/* 短屏手机让正文承接滚动，底部确认仍由弹窗固定，避免把三维画布挤成窄条。 */
@media (max-width: 620px) and (max-height: 660px) {
  .pose-picker-dialog :deep(.library-dialog-content) {
    display: block;
    overflow-y: auto;
  }
  .pose-picker {
    min-height: 100%;
  }
}
</style>
