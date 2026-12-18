<script setup lang="ts">
import { useErrorToast, useInfoToast } from '../shared/useErrorToast'

/**
 * 图片生成页面的展示层。
 * 表单、结果预览与各类弹窗通过 useWorkspace 统一协调，模板不直接执行网络请求。
 */
import {
  IconAdjustmentsHorizontal,
  IconAlertCircle,
  IconDownload,
  IconEdit,
  IconLayersIntersect,
  IconArrowUpRight,
  IconLoader2,
  IconBookmark,
  IconMaximize,
  IconPhoto,
  IconPhotoPlus,
  IconCopy,
  IconRefresh,
  IconSparkles,
  IconX,
} from '@tabler/icons-vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { isInitialLoad } from '../router'
import { useRecommendations } from '../features/library/useRecommendations'
import type { LibraryItem } from '../features/library/types'
import CatalogCard from '../features/library/components/CatalogCard.vue'
import TemplateDetail from '../features/library/components/TemplateDetail.vue'
import TemplateDetailActions from '../features/library/components/TemplateDetailActions.vue'
import { formatSize, pending } from '../api'
import { usageSummary } from '../domain/usage'
import { useWorkspace } from '../features/generation/useWorkspace'
import CreationHeading from '../features/generation/CreationHeading.vue'
import JobStatus from '../components/JobStatus.vue'
import JobFailureReason from '../components/JobFailureReason.vue'
import ImageViewer from '../components/ImageViewer.vue'
import DrawingSettings from '../components/DrawingSettings.vue'
import PromptEditor from '../components/PromptEditor.vue'
import LibraryPicker from '../features/library/LibraryPicker.vue'
import LibraryDialog from '../features/library/components/LibraryDialog.vue'
import SaveRecipeDialog from '../features/generation/SaveRecipeDialog.vue'
import ImageEditConfirm from '../features/generation/ImageEditConfirm.vue'
import { fieldRule, textError } from '../shared/form'
import type { StudioFormHandle } from '../shared/form'
import { MAX_PROMPT_LENGTH } from '../domain/prompt'
const route = useRoute()
const router = useRouter()
// 浏览器刷新或直接打开带任务 id 的地址时回到创作初始状态；站内导航（提交后展示
// 结果面板、历史页进入任务、携图编辑）属于后续导航，不受影响。
if (route.params.id && isInitialLoad()) void router.replace({ name: 'workspace' })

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
  recipeOpen,
  recipeJob,
  selectionBusy,
  pendingSelection,
  openLibrary,
  openRecipe,
  savedRecipe,
  inspiration,
  chooseSaved,
  session,
  ready,
  models,
  modelsError,
  modelsLoading,
  modelsLoaded,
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
  clearCreation,
  regenerate,
  submit,
} = useWorkspace()

const recommendations = useRecommendations()
const creationForm = ref<StudioFormHandle>()
const creationRules = {
  prompt: fieldRule((value) => textError(value, '提示词', MAX_PROMPT_LENGTH)),
}
async function submitCreation() {
  if (busy.value) return
  if (!session.value.user) {
    requireAccount()
    return
  }
  if (!(await creationForm.value?.validate())) return
  await submit()
}
/** 提交生图、生成成功/失败或查看历史任务时切换为左右双栏：表单居左，结果面板居右。 */
const hasStage = computed(() => Boolean(selectedId.value || job.value || detailLoading.value))
// 大图加载期间显示明确的加载态，避免结果区出现无指示的空白块。
const imageLoading = ref(false)
watch(
  () => `${image.value?.id ?? ''}:${image.value?.url ?? ''}`,
  () => {
    imageLoading.value = Boolean(image.value)
  },
  { immediate: true },
)
const selectedInspiration = ref<LibraryItem | null>(null)
const inspirationDetail = ref<InstanceType<typeof TemplateDetail>>()
const composerFocused = ref(false)
/** 在表单内部切换输入、上传和设置按钮时保持暂停，不因焦点换到子元素而恢复。 */
function composerFocusOut(event: FocusEvent) {
  composerFocused.value =
    event.relatedTarget instanceof Node &&
    (event.currentTarget as HTMLElement).contains(event.relatedTarget)
}

useErrorToast(error)
useErrorToast(modelsError)
useErrorToast(detailError)
useInfoToast(() => draft.libraryNotice)
useErrorToast(() =>
  session.value.user && modelsLoaded.value && !models.value.length && !modelsError.value
    ? '暂无可用模型，请联系管理员配置渠道与模型。'
    : '',
)
useErrorToast(() =>
  draft.reference && selectedModel.value && !selectedModel.value.supports_reference
    ? '当前模型只支持文生图，请切换模型或移除参考图。'
    : '',
)
// 失败提醒只在页面停留期间任务转为失败时出现；刷新载入的已失败任务不重复弹提示。
let observedStatus: string | null = null
useErrorToast(() => {
  const current = job.value
  const status = current?.status ?? ''
  const turnedFailed =
    observedStatus !== null &&
    status !== observedStatus &&
    (status === 'failed' || status === 'uncertain')
  observedStatus = status
  return turnedFailed ? current!.error || '图片生成失败，请重新生成。' : ''
})
</script>

<template>
  <section
    class="workspace page-section"
    :class="{ 'workspace-split': hasStage }"
    aria-labelledby="workspace-title"
  >
    <div class="creation-center">
      <CreationHeading
        :paused="
          composerFocused ||
          !!draft.prompt.trim() ||
          busy ||
          settingsOpen ||
          libraryOpen ||
          recipeOpen ||
          !!selectedInspiration
        "
        :editing="editing"
      />
      <StudioForm
        ref="creationForm"
        :model="draft"
        :rules="creationRules"
        novalidate
        class="prompt-composer"
        :class="{ 'drag-active': dragActive }"
        aria-label="图片创作表单"
        @focusin="composerFocused = true"
        @focusout="composerFocusOut"
        @submit="submitCreation"
        @dragover="dragReference"
        @dragleave.self="dragActive = false"
        @drop="dropReference"
      >
        <div v-if="editing" class="image-edit-notice" role="status">
          <span>正在编辑原图，描述你希望修改的部分。</span
          ><ElButton
            link
            class="studio-action text-button"
            :disabled="busy"
            @click="leaveImageEdit"
          >
            退出编辑
          </ElButton>
        </div>

        <ElFormItem prop="prompt"
          ><PromptEditor
            id="generation-prompt"
            :ref="setPromptEditor"
            v-model="draft.prompt"
            :label="editing ? '修改要求' : '提示词'"
            :placeholder="
              editing
                ? '保留你喜欢的部分，描述希望调整的细节…'
                : '描述你想创作的画面。主体、场景、光线，或一个小小的想法…'
            "
            :disabled="busy"
            :min-height="220"
            compact
          >
            <template #heading-extra>
              <ElButton
                link
                class="studio-action text-button"
                aria-label="清空提示词并收起生成结果"
                :disabled="busy || (!draft.prompt && !selectedId)"
                @click="clearCreation"
              >
                清空
              </ElButton>
            </template>
          </PromptEditor></ElFormItem
        >
        <input
          ref="referenceInput"
          class="file-input"
          type="file"
          multiple
          accept="image/png,image/jpeg,image/webp"
          aria-label="添加参考图"
          @change="referenceChanged"
        />
        <div v-if="referencePreviews.length" class="composer-references">
          <span class="reference-count"
            >参考图<strong
              >{{ draft.references.length }} / {{ currentReferenceLimit }}</strong
            ></span
          >
          <div class="reference-list" role="list" aria-label="已选参考图，按编号提交">
            <div
              v-for="(reference, index) in referencePreviews"
              :key="reference.id"
              class="reference-chip"
              role="listitem"
            >
              <img :src="reference.url" :alt="`参考图${index + 1}`" />
              <span class="reference-copy" :title="reference.name"
                ><strong
                  >图{{ index + 1
                  }}<small v-if="draft.editSource?.referenceId === reference.id"
                    >编辑原图</small
                  ></strong
                ><span>{{ reference.name }}</span></span
              >
              <ElButton
                link
                class="studio-action icon-button"
                :disabled="busy"
                :aria-label="`移除参考图${index + 1}`"
                @click="removeReference(reference.id)"
              >
                <IconX />
              </ElButton>
            </div>
          </div>
        </div>

        <div class="composer-footer">
          <div class="reference-actions" role="group" aria-label="参考图来源">
            <ElButton
              text
              class="composer-attachment"
              aria-label="上传参考图"
              title="上传参考图，也可直接拖入编辑区"
              :disabled="busy"
              @click="referenceInput?.click()"
            >
              <IconPhotoPlus aria-hidden="true" />参考图
            </ElButton>
            <ElButton
              text
              class="composer-attachment"
              :disabled="busy"
              @click="openLibrary('assets')"
            >
              <IconPhoto aria-hidden="true" />我的素材
            </ElButton>
          </div>
          <div class="composer-settings">
            <ElButton
              text
              class="model-trigger"
              :title="selectedModel?.name || '选择模型'"
              :disabled="busy || !ready || modelsLoading || (!!session.user && !models.length)"
              aria-haspopup="dialog"
              :aria-expanded="settingsOpen"
              @click="openSettings"
            >
              <IconLayersIntersect aria-hidden="true" /><span class="model-name">{{
                modelsLoading ? '读取模型…' : selectedModel?.name || '选择模型'
              }}</span>
            </ElButton>
            <ElButton
              text
              class="settings-compact"
              :disabled="busy || !ready || modelsLoading || (!!session.user && !models.length)"
              aria-label="打开画图设置"
              :title="settingsSummary"
              aria-haspopup="dialog"
              :aria-expanded="settingsOpen"
              @click="openSettings"
            >
              <IconAdjustmentsHorizontal aria-hidden="true" /><span class="settings-summary">{{
                settingsSummary
              }}</span>
            </ElButton>
            <ElButton
              text
              class="recipe-save-trigger"
              aria-label="保存当前配方"
              title="保存提示词、画图设置和参考图"
              :disabled="busy || !draft.prompt.trim()"
              @click="openRecipe(null)"
            >
              <IconBookmark />
            </ElButton>
          </div>
          <ElButton
            type="primary"
            native-type="submit"
            class="generate-button"
            :loading="busy"
            :disabled="busy || !ready || (session.user !== null && !models.length)"
          >
            <IconSparkles v-if="!busy" aria-hidden="true" />{{
              editBusy
                ? '读取原图…'
                : busy
                  ? '正在提交…'
                  : session.user
                    ? `生成 ${draft.count} 张`
                    : '登录后生成'
            }}
          </ElButton>
        </div>
        <ElButton link v-if="modelsError" class="studio-action text-button" @click="loadModels">
          重新读取模型
        </ElButton>
      </StudioForm>
      <p class="composer-hint">
        支持拖入参考图 · 图片与记录保留
        {{ session.settings?.image_retention_days ?? 7 }} 天，请及时下载
      </p>
    </div>
    <section
      v-if="selectedId || job || detailLoading"
      class="generation-stage work-panel"
      aria-labelledby="result-title"
      :aria-busy="detailLoading"
    >
      <div class="panel-heading">
        <div class="stage-title">
          <h2 id="result-title"><IconPhoto aria-hidden="true" /> 生成结果</h2>
          <JobStatus v-if="job" :status="job.status" aria-live="polite" />
        </div>
        <ElButton link v-if="job" class="studio-action text-button" @click="openRecipe(job)">
          <IconBookmark />保存这次配方
        </ElButton>
        <ElButton
          link
          v-if="image"
          class="studio-action icon-button boxed"
          aria-label="编辑图片"
          title="编辑图片"
          :disabled="busy"
          @click="editImage(image)"
        >
          <IconEdit />
        </ElButton>
        <a
          v-if="image"
          class="icon-button boxed"
          :href="image.download_url"
          download
          aria-label="下载原图"
          title="下载原图"
          ><IconDownload
        /></a>
      </div>

      <div class="stage-body">
        <ElButton
          link
          v-if="image"
          :key="image.id"
          class="studio-action result-image reveal-result"
          :class="{ 'image-pending': imageLoading }"
          aria-label="放大预览生成图片"
          @click="preview = image"
        >
          <img :src="image.url" alt="AI 生成结果" @load="imageLoading = false" />
          <span v-if="imageLoading" class="image-loading-state" role="status">
            <IconLoader2 class="spinner" aria-hidden="true" />
            <span>正在加载图片…</span>
          </span>
          <span v-else class="zoom-indicator"><IconMaximize aria-hidden="true" /></span>
        </ElButton>
        <div v-else class="stage-state" :class="{ 'stage-ready': !selectedId }" aria-live="polite">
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
            <JobFailureReason :error="job.error" />
            <ElButton
              type="primary"
              :disabled="busy || !ready || modelsLoading"
              @click="regenerate"
            >
              <IconRefresh aria-hidden="true" />重新生成
            </ElButton>
          </template>
          <template v-else>
            <IconPhoto class="state-icon" aria-hidden="true" />

            <ElButton v-if="!session.user" @click="requireAccount"> 登录后查看 </ElButton>
          </template>
        </div>

        <div v-if="job" class="result-meta">
          <span
            ><StudioTime :value="job.created_at" /> · {{ job.model_name }} ·
            {{ formatSize(job.size) }}</span
          >
          <ElButton link class="studio-action text-button" @click="usePrompt(job.prompt)">
            <IconCopy /> 复用提示词
          </ElButton>
        </div>
        <div v-if="job" class="result-facts">
          <span>{{ job.has_reference ? `${job.reference_count || 1} 张参考图` : '文生图' }}</span>
          <span>{{ job.images.length }} / {{ job.count }} 张已生成</span>
          <span v-if="job.background && job.background !== 'auto'">{{
            backgroundLabels[job.background]
          }}</span>
          <span v-if="job.quality && job.quality !== 'auto'">{{ qualityLabels[job.quality] }}</span>
          <span v-if="usageSummary(job.usage)">{{ usageSummary(job.usage) }}</span>
          <span v-if="job.duration_seconds != null">{{ Math.round(job.duration_seconds) }} 秒</span>
          <span v-if="job.expires_at">保留至 <StudioTime :value="job.expires_at" /></span>
        </div>
        <div
          v-if="job && job.images.length > 1"
          class="image-strip"
          aria-label="本次生成的全部图片"
        >
          <ElButton
            link
            class="studio-action"
            v-for="(result, index) in job.images"
            :key="result.id"
            :aria-pressed="index === selectedIndex"
            :aria-label="`查看第 ${index + 1} 张图片`"
            @click="selectedIndex = index"
          >
            <img :src="result.url" alt="" loading="lazy" />
          </ElButton>
        </div>
      </div>
    </section>

    <section class="starter-gallery" aria-labelledby="starter-title">
      <header class="starter-heading">
        <h2 id="starter-title">从灵感开始</h2>
        <div class="button-row">
          <ElButton
            link
            class="studio-action text-button"
            :disabled="recommendations.loading.value"
            @click="recommendations.load"
          >
            <IconRefresh />换一组</ElButton
          ><ElButton link class="studio-action text-button" @click="openLibrary('discover')">
            探索素材库 <IconArrowUpRight />
          </ElButton>
        </div>
      </header>
      <div v-if="recommendations.items.value.length" class="starter-grid">
        <CatalogCard
          v-for="item in recommendations.items.value"
          :key="item.id"
          :item="item"
          uniform
          @open="selectedInspiration = $event"
          @favorite="recommendations.favorite"
        />
      </div>
      <p v-else class="muted">
        {{
          recommendations.loading.value
            ? '正在读取素材…'
            : '暂无可用灵感素材，管理员添加或同步后会在这里随机展示。'
        }}
      </p>
    </section>
    <LibraryDialog
      v-if="selectedInspiration"
      :title="selectedInspiration.title"
      wide
      @close="selectedInspiration = null"
      ><TemplateDetail
        ref="inspirationDetail"
        :item="selectedInspiration"
        @apply="
          (item, values, mode) => {
            inspiration(item, values, mode)
            selectedInspiration = null
          }
        " /><template #footer
        ><TemplateDetailActions
          :overwrites="!!draft.prompt.trim()"
          @apply="inspirationDetail?.apply($event)" /></template
    ></LibraryDialog>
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
        <p>将替换当前提示词、设置和参考图。</p>
      </div>
      <template #footer>
        <ElButton :disabled="selectionBusy" @click="pendingSelection = null"> 取消</ElButton
        ><ElButton
          type="primary"
          :disabled="selectionBusy"
          @click="chooseSaved(pendingSelection!, true)"
        >
          {{ selectionBusy ? '正在读取…' : '确认替换' }}
        </ElButton>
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
        output_format: draft.output_format,
        output_compression: draft.output_compression,
        complexity: draft.complexity,
        moderation: draft.moderation,
        input_fidelity: draft.input_fidelity,
      }"
      :mask="draft.mask"
      :markup="draft.markup"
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
      :urls="job?.images.map((image) => image.url)"
      :download="preview?.download_url"
      label="生成图片"
      :editable="!!preview"
      :edit-busy="busy"
      @switch="preview = job?.images.find((image) => image.url === $event) || null"
      @edit="preview && editImage(preview)"
      @close="preview = null"
    />
  </section>
</template>
