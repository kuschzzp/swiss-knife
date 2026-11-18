<script setup lang="ts">
/**
 * 图片生成页面的展示层。
 * 表单、结果预览与各类弹窗通过 useWorkspace 统一协调，模板不直接执行网络请求。
 */
import {
  IconAdjustmentsHorizontal,
  IconAlertCircle,
  IconChevronRight,
  IconDownload,
  IconEdit,
  IconLayersIntersect,
  IconLoader2,
  IconBookmark,
  IconWalk,
  IconMaximize,
  IconPhoto,
  IconPhotoPlus,
  IconCopy,
  IconSparkles,
  IconX,
} from '@tabler/icons-vue'
import { formatDate, formatSize, pending } from '../api'
import { useWorkspace } from '../features/generation/useWorkspace'
import JobStatus from '../components/JobStatus.vue'
import ImageViewer from '../components/ImageViewer.vue'
import DrawingSettings from '../components/DrawingSettings.vue'
import PromptEditor from '../components/PromptEditor.vue'
import LibraryPicker from '../features/library/LibraryPicker.vue'
import PosePicker from '../features/poses/PosePicker.vue'
import LibraryDialog from '../features/library/components/LibraryDialog.vue'
import SaveRecipeDialog from '../features/generation/SaveRecipeDialog.vue'
import ImageEditConfirm from '../features/generation/ImageEditConfirm.vue'
const {
  editing,
  editBusy,
  pendingEdit,
  editImage,
  cancelEditSelection,
  leaveImageEdit,
  libraryFailed,
  libraryOpen,
  libraryInitialTab,
  poseOpen,
  recipeOpen,
  recipeJob,
  selectionBusy,
  pendingSelection,
  openLibrary,
  openPose,
  openRecipe,
  savedRecipe,
  inspiration,
  chooseSaved,
  poseSelected,
  session,
  ready,
  models,
  modelsError,
  modelsLoading,
  draft,
  selectedModel,
  requireAccount,
  loadModels,
  setPromptEditor,
  referenceInput,
  referencePreviews,
  currentReferenceLimit,
  removeReference,
  selectedIndex,
  selectedId,
  job,
  image,
  preview,
  busy,
  detailLoading,
  detailError,
  error,
  dragActive,
  needReference,
  settingsOpen,
  qualityLabels,
  backgroundLabels,
  settingsSummary,
  openSettings,
  applySettings,
  referenceChanged,
  dragReference,
  dropReference,
  usePrompt,
  submit,
} = useWorkspace()
</script>

<template>
  <section class="workspace page-section" aria-labelledby="workspace-title">
    <h1 id="workspace-title" class="sr-only">图片生成</h1>

    <div class="workspace-grid">
      <form
        class="prompt-composer work-panel"
        :class="{ 'drag-active': dragActive }"
        aria-labelledby="composer-title"
        @submit.prevent="submit"
        @dragover="dragReference"
        @dragleave.self="dragActive = false"
        @drop="dropReference"
      >
        <div class="panel-heading">
          <h2 id="composer-title">
            <IconSparkles aria-hidden="true" /> {{ editing ? '编辑图片' : '创作设置' }}
          </h2>
          <button
            class="text-button"
            type="button"
            :disabled="busy"
            @click="openLibrary('discover')"
          >
            <IconLayersIntersect /> 选择灵感
          </button>
        </div>

        <div class="composer-body">
          <div v-if="editing" class="image-edit-notice" role="status">
            <span>请描述需要修改的内容，也可以继续添加人物、场景或姿势参考。</span>
            <button class="text-button" type="button" :disabled="busy" @click="leaveImageEdit">
              退出编辑
            </button>
          </div>
          <p
            v-if="draft.libraryNotice"
            class="inline-message workspace-library-notice"
            role="status"
          >
            {{ draft.libraryNotice
            }}<button class="text-button" type="button" @click="draft.libraryNotice = ''">
              知道了
            </button>
          </p>
          <PromptEditor
            id="generation-prompt"
            :ref="setPromptEditor"
            v-model="draft.prompt"
            :label="editing ? '修改要求' : '提示词'"
            :placeholder="
              editing
                ? '例如：保留人物和构图，将背景改成海边日落，衣服改为白色。'
                : '描述主体、场景与风格，也可以用 Markdown 组织构图和细节要求。'
            "
            :disabled="busy"
            :min-height="300"
          />

          <div class="reference-field">
            <div class="field-heading">
              <span>参考图</span
              ><span class="field-meta"
                >{{ draft.references.length }} 张 · 当前模型最多
                {{ currentReferenceLimit }} 张</span
              >
            </div>
            <div class="reference-actions" role="group" aria-label="参考图来源">
              <button
                class="button secondary"
                type="button"
                :disabled="busy"
                @click="referenceInput?.click()"
              >
                <IconPhotoPlus />添加图片
              </button>
              <button
                class="button secondary"
                type="button"
                :disabled="busy"
                @click="openLibrary('assets')"
              >
                <IconPhoto />我的素材
              </button>
              <button class="button secondary" type="button" :disabled="busy" @click="openPose">
                <IconWalk />选择姿势
              </button>
            </div>
            <input
              ref="referenceInput"
              class="file-input"
              type="file"
              multiple
              accept="image/png,image/jpeg,image/webp"
              aria-label="添加参考图"
              @change="referenceChanged"
            />
            <div
              v-if="referencePreviews.length"
              class="reference-list"
              role="list"
              aria-label="已选参考图，按编号提交"
            >
              <div
                v-for="(reference, index) in referencePreviews"
                :key="reference.id"
                class="reference-chip"
                role="listitem"
              >
                <img :src="reference.url" :alt="`参考图${index + 1}`" />
                <span class="reference-copy" :title="reference.name">
                  <strong
                    >图{{ index + 1
                    }}<small v-if="draft.editSource?.referenceId === reference.id">编辑原图</small
                    ><small v-else-if="reference.source === 'pose'">姿势</small></strong
                  >
                  <span>{{ reference.name }}</span>
                </span>
                <button
                  class="icon-button"
                  type="button"
                  :disabled="busy"
                  :aria-label="`移除参考图${index + 1}`"
                  @click="removeReference(reference.id)"
                >
                  <IconX />
                </button>
              </div>
            </div>
            <p v-if="needReference" class="reference-needed">请添加模板或配方所需的参考图。</p>
          </div>

          <div class="drawing-configuration" role="group" aria-label="画图设置与配方">
            <button
              class="drawing-settings-trigger"
              type="button"
              :disabled="busy || !ready || modelsLoading || (!!session.user && !models.length)"
              aria-haspopup="dialog"
              :aria-expanded="settingsOpen"
              @click="openSettings"
            >
              <span class="settings-trigger-icon"><IconAdjustmentsHorizontal /></span>
              <span class="settings-trigger-copy"
                ><span
                  ><strong>画图设置</strong
                  ><small>{{
                    modelsLoading ? '正在读取模型…' : selectedModel?.name || '登录后选择模型'
                  }}</small></span
                ><span>{{ settingsSummary }}</span></span
              >
              <IconChevronRight class="settings-trigger-arrow" />
            </button>

            <button
              class="recipe-save-trigger"
              type="button"
              title="保存当前提示词、画图设置和参考图"
              :disabled="busy || !draft.prompt.trim()"
              @click="openRecipe(null)"
            >
              <IconBookmark aria-hidden="true" /><span>保存配方</span>
            </button>
          </div>

          <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>
          <p
            v-else-if="session.user && !modelsLoading && !models.length"
            class="inline-message"
            role="status"
          >
            {{ modelsError || '暂无可用生图模型，请联系管理员。' }}
            <button v-if="modelsError" class="text-button" type="button" @click="loadModels">
              重试
            </button>
          </p>
          <p
            v-else-if="draft.reference && selectedModel && !selectedModel.supports_reference"
            class="inline-message"
            role="status"
          >
            当前模型只支持文生图。请切换模型或移除参考图。
          </p>

          <button
            class="button primary generate-button"
            type="submit"
            :disabled="busy || !ready || (session.user !== null && !models.length)"
          >
            <IconLoader2 v-if="busy" class="spinner" aria-hidden="true" />
            <IconSparkles v-else aria-hidden="true" />
            {{
              editBusy
                ? '正在读取原图…'
                : busy
                  ? '正在提交…'
                  : session.user
                    ? `生成 ${draft.count} 张${editing ? '编辑图片' : '图片'}`
                    : '登录后生成'
            }}
          </button>
        </div>
      </form>

      <section
        class="generation-stage work-panel"
        aria-labelledby="result-title"
        :aria-busy="detailLoading"
      >
        <div class="panel-heading">
          <div class="stage-title">
            <h2 id="result-title"><IconPhoto aria-hidden="true" /> 生成结果</h2>
            <JobStatus v-if="job" :status="job.status" aria-live="polite" />
          </div>
          <button v-if="job" class="text-button" type="button" @click="openRecipe(job)">
            <IconBookmark />保存这次配方
          </button>
          <button
            v-if="image"
            class="button secondary small"
            type="button"
            :disabled="busy"
            @click="editImage(image)"
          >
            <IconEdit />编辑图片
          </button>
          <a v-if="image" class="button secondary small" :href="image.download_url" download
            ><IconDownload /> 下载原图</a
          >
        </div>

        <div class="stage-body">
          <button
            v-if="image"
            :key="image.id"
            type="button"
            class="result-image reveal-result"
            aria-label="放大预览生成图片"
            @click="preview = image"
          >
            <img :src="image.url" alt="AI 生成结果" />
            <span class="zoom-indicator"><IconMaximize aria-hidden="true" /></span>
          </button>
          <div
            v-else
            class="stage-state"
            :class="{ 'stage-ready': !selectedId }"
            aria-live="polite"
          >
            <template v-if="detailLoading || (job && pending(job))">
              <IconLoader2 class="spinner state-icon" aria-hidden="true" />
              <p>
                {{
                  detailLoading
                    ? '正在读取创作'
                    : job?.status === 'queued'
                      ? '任务已进入队列'
                      : '正在生成图片'
                }}
              </p>
            </template>
            <template v-else-if="job?.status === 'failed' || job?.status === 'uncertain'">
              <IconAlertCircle class="state-icon" aria-hidden="true" />
              <p>
                {{
                  job.error ||
                  (job.status === 'uncertain'
                    ? '生成结果待确认'
                    : '生成失败，可以调整设置后再次提交。')
                }}
              </p>
            </template>
            <template v-else-if="!selectedId">
              <div class="creation-orbit" aria-hidden="true"><IconSparkles /></div>
              <span class="stage-empty-label">从你的想法开始</span>
              <ol class="creation-steps">
                <li><span>01</span> 编写提示词或套用模板</li>
                <li><span>02</span> 选择模型与参考图</li>
                <li><span>03</span> 生成后在这里预览和下载</li>
              </ol>
            </template>
            <template v-else>
              <IconPhoto class="state-icon" aria-hidden="true" />
              <p>
                {{
                  detailError ||
                  (session.user ? '图片可能已经过期或被清理。' : '登录后查看你的创作记录。')
                }}
              </p>
              <button
                v-if="!session.user"
                class="button outline"
                type="button"
                @click="requireAccount"
              >
                登录后查看
              </button>
            </template>
          </div>

          <div v-if="job" class="result-meta">
            <span
              >{{ formatDate(job.created_at) }} · {{ job.model_name }} ·
              {{ formatSize(job.size) }}</span
            >
            <button class="text-button" type="button" @click="usePrompt(job.prompt)">
              <IconCopy /> 复用提示词
            </button>
          </div>
          <div v-if="job" class="result-facts">
            <span>{{ job.has_reference ? `${job.reference_count || 1} 张参考图` : '文生图' }}</span>
            <span>{{ job.images.length }} / {{ job.count }} 张已生成</span>
            <span v-if="job.background && job.background !== 'auto'">{{
              backgroundLabels[job.background]
            }}</span>
            <span v-if="job.quality && job.quality !== 'auto'">{{
              qualityLabels[job.quality]
            }}</span>
            <span v-if="job.duration_seconds != null"
              >{{ Math.round(job.duration_seconds) }} 秒</span
            >
            <span v-if="job.expires_at">保留至 {{ formatDate(job.expires_at) }}</span>
          </div>
          <div
            v-if="job && job.images.length > 1"
            class="image-strip"
            aria-label="本次生成的全部图片"
          >
            <button
              v-for="(result, index) in job.images"
              :key="result.id"
              type="button"
              :aria-pressed="index === selectedIndex"
              :aria-label="`查看第 ${index + 1} 张图片`"
              @click="selectedIndex = index"
            >
              <img :src="result.url" alt="" loading="lazy" />
            </button>
          </div>
        </div>
      </section>
    </div>

    <LibraryPicker
      v-if="libraryOpen && session.user"
      :initial-tab="libraryInitialTab"
      :busy="selectionBusy"
      :error="error"
      @close="libraryOpen = false"
      @apply="inspiration"
      @select-asset="chooseSaved($event)"
      @apply-recipe="chooseSaved($event)"
      @failed="libraryFailed"
    />
    <PosePicker
      v-if="poseOpen && session.user"
      :has-reference="!!draft.reference"
      :external-error="error"
      @close="poseOpen = false"
      @select="poseSelected"
    />
    <SaveRecipeDialog
      v-if="recipeOpen && session.user"
      :job="recipeJob"
      @close="recipeOpen = false"
      @saved="savedRecipe"
    />
    <LibraryDialog
      v-if="pendingSelection && session.user"
      title="替换当前创作内容？"
      :busy="selectionBusy"
      @close="pendingSelection = null"
      ><div class="workspace-replace">
        <p>将替换当前提示词、设置和参考图。已提交的任务不会改变。</p>
        <p v-if="error" class="inline-message error">{{ error }}</p>
      </div>
      <template #footer>
        <button
          class="button secondary"
          type="button"
          :disabled="selectionBusy"
          @click="pendingSelection = null"
        >
          取消</button
        ><button
          class="button primary"
          type="button"
          :disabled="selectionBusy"
          @click="chooseSaved(pendingSelection!, true)"
        >
          {{ selectionBusy ? '正在读取…' : '确认替换' }}
        </button>
      </template></LibraryDialog
    >
    <DrawingSettings
      v-if="settingsOpen"
      :value="{
        model: draft.model,
        size: draft.size,
        count: draft.count,
        quality: draft.quality,
        background: draft.background,
      }"
      :models="models"
      :remaining="session.quota?.remaining ?? null"
      :has-reference="!!draft.reference"
      :reference-count="draft.references.length"
      :external-error="error"
      @close="settingsOpen = false"
      @apply="applySettings"
    />
    <ImageEditConfirm
      v-if="pendingEdit && session.user"
      :busy="editBusy"
      :error="error"
      @close="cancelEditSelection"
      @confirm="pendingEdit && editImage(pendingEdit, true)"
    />
    <ImageViewer
      :url="preview?.url || null"
      :download="preview?.download_url"
      label="生成图片"
      :editable="!!preview"
      :edit-busy="busy"
      @edit="preview && editImage(preview)"
      @close="preview = null"
    />
  </section>
</template>

<style scoped>
.image-edit-notice {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 16px;
  padding: 12px;
  border-radius: 10px;
  color: var(--blue);
  background: var(--blue-tint);
  font-size: 12px;
  line-height: 1.7;
}
.image-edit-notice span {
  flex: 1;
}
.image-edit-notice button {
  flex: none;
}
/* 参考图的三种来源共享一行，姿势入口不再悬浮在提示词上方。 */
.reference-actions {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}
.reference-actions > .button {
  min-width: 0;
  min-height: 38px;
  padding: 8px 6px;
  gap: 5px;
  border-radius: 10px;
  font-size: 12px;
}
.reference-actions > .button svg {
  width: 14px;
  height: 14px;
}
.reference-field .reference-chip {
  margin: 0;
  min-width: 0;
  padding: 8px;
  gap: 8px;
}
.reference-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  margin-top: 8px;
}
.reference-copy {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 4px;
}
.reference-copy strong {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  font-weight: 550;
}
.reference-copy small {
  color: var(--blue);
  font-size: 10px;
  font-weight: 400;
}
.reference-copy > span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--muted);
  font-size: 11px;
}
@media (max-width: 400px) {
  .reference-list {
    grid-template-columns: minmax(0, 1fr);
  }
}
/* 配方保存与当前画图设置并排，结果区仍可单独保存历史任务的配方。 */
.drawing-configuration {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 76px;
  align-items: stretch;
  gap: 8px;
}
.recipe-save-trigger {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 10px 6px;
  border: 1px solid var(--line);
  border-radius: 14px;
  color: var(--muted);
  background: #fff;
  font-size: 11px;
  transition:
    color 0.18s,
    border-color 0.18s,
    background-color 0.18s;
}
.recipe-save-trigger:hover:not(:disabled) {
  border-color: #c5d8f1;
  color: var(--blue);
  background: var(--blue-tint);
}
.recipe-save-trigger:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 3px;
}
.recipe-save-trigger svg {
  width: 18px;
  height: 18px;
}
.workspace-library-notice {
  margin-bottom: 18px;
  font-size: 11px;
  line-height: 1.7;
}
.workspace-replace {
  padding: 24px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.8;
}

.drawing-settings-trigger {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fff;
  color: var(--ink);
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.18s,
    background-color 0.18s;
}
.drawing-settings-trigger:hover:not(:disabled) {
  border-color: #c5d8f1;
  background: var(--panel);
}
.drawing-settings-trigger:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 3px;
}
.drawing-settings-trigger:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.settings-trigger-icon {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  flex: none;
  color: var(--muted);
  border-radius: 11px;
  background: var(--panel);
}
.settings-trigger-icon svg {
  width: 19px;
  height: 19px;
}
.settings-trigger-copy {
  display: grid;
  gap: 5px;
  min-width: 0;
  flex: 1;
}
.settings-trigger-copy > span:first-child {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}
.settings-trigger-copy strong {
  font-size: 13px;
  font-weight: 650;
}
.settings-trigger-copy small {
  max-width: 190px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--muted);
  font-size: 10px;
}
.settings-trigger-copy > span:last-child {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.6;
}
.settings-trigger-arrow {
  width: 16px;
  height: 16px;
  flex: none;
  color: var(--muted);
}
@media (prefers-reduced-motion: reduce) {
  .drawing-settings-trigger,
  .recipe-save-trigger {
    transition: none;
  }
}
</style>
