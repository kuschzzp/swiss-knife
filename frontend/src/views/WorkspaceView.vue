<script setup lang="ts">
import {
  IconAdjustmentsHorizontal, IconAlertCircle, IconChevronDown, IconChevronRight, IconDownload, IconHistory, IconLayersIntersect,
  IconLoader2, IconMaximize, IconPhoto, IconPhotoPlus, IconPlus, IconCopy, IconSparkles, IconX,
} from '@tabler/icons-vue'
import { formatDate, formatSize, pending } from '../api'
import { useWorkspace } from '../features/generation/useWorkspace'
import JobStatus from '../components/JobStatus.vue'
import ImageViewer from '../components/ImageViewer.vue'
import DrawingSettings from '../components/DrawingSettings.vue'
import PromptEditor from '../components/PromptEditor.vue'
const { session, ready, models, modelsError, modelsLoading, railOpen, draft, selectedModel, requireAccount, loadModels, promptEditor, referenceInput, referenceUrl, selectedIndex, selectedId, job, image, preview, busy, detailLoading, detailError, error, dragActive, recent, needReference, settingsOpen, qualityLabels, backgroundLabels, settingsSummary, openSettings, applySettings, referenceChanged, dragReference, dropReference, newCreation, usePrompt, submit } = useWorkspace()
</script>

<template>
  <section class="workspace page-section" aria-labelledby="workspace-title">
    <header class="page-heading">
      <div class="page-identity">
        <span class="page-icon"><IconSparkles aria-hidden="true" /></span>
        <h1 id="workspace-title">图片生成</h1>
      </div>
      <button class="button secondary" type="button" :disabled="busy" @click="newCreation"><IconPlus /> 新建创作</button>
    </header>

    <div class="workspace-grid">
      <form class="prompt-composer work-panel" :class="{ 'drag-active': dragActive }" aria-labelledby="composer-title" @submit.prevent="submit" @dragover="dragReference" @dragleave.self="dragActive = false" @drop="dropReference">
        <div class="panel-heading">
          <h2 id="composer-title"><IconSparkles aria-hidden="true" /> 创作设置</h2>
          <RouterLink class="text-button" :to="{ name: 'templates' }"><IconLayersIntersect /> 套用模板</RouterLink>
        </div>

        <div class="composer-body">
          <PromptEditor id="generation-prompt" ref="promptEditor" v-model="draft.prompt" label="提示词"
            placeholder="描述主体、场景与风格，也可以用 Markdown 组织构图和细节要求。" :disabled="busy" :min-height="300" />

          <div class="reference-field">
            <div class="field-heading"><span>参考图</span><span class="field-meta">{{ draft.templateRequiresReference ? '模板必填' : '可选' }}</span></div>
            <button v-if="!draft.reference" class="button reference-upload" type="button" :disabled="busy" @click="referenceInput?.click()"><IconPhotoPlus /> 上传或拖入图片</button>
            <input ref="referenceInput" class="file-input" type="file" accept="image/png,image/jpeg,image/webp" aria-label="添加参考图" @change="referenceChanged">
            <div v-if="draft.reference" class="reference-chip">
              <img :src="referenceUrl" alt="已选参考图">
              <button class="text-button" type="button" :title="draft.reference.name" :disabled="busy" @click="referenceInput?.click()">{{ draft.reference.name }}</button>
              <button class="icon-button" type="button" :disabled="busy" aria-label="移除参考图" @click="draft.reference = null"><IconX /></button>
            </div>
            <p v-if="needReference" class="reference-needed">请上传此模板需要的参考图。</p>
          </div>

          <button class="drawing-settings-trigger" type="button" :disabled="busy || !ready || modelsLoading || (!!session.user && !models.length)"
            aria-haspopup="dialog" :aria-expanded="settingsOpen" @click="openSettings">
            <span class="settings-trigger-icon"><IconAdjustmentsHorizontal /></span>
            <span class="settings-trigger-copy"><span><strong>画图设置</strong><small>{{ modelsLoading ? '正在读取模型…' : selectedModel?.name || '登录后选择模型' }}</small></span><span>{{ settingsSummary }}</span></span>
            <IconChevronRight class="settings-trigger-arrow" />
          </button>

          <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>
          <p v-else-if="session.user && !modelsLoading && !models.length" class="inline-message" role="status">
            {{ modelsError || '暂无可用生图模型，请联系管理员。' }}
            <button v-if="modelsError" class="text-button" type="button" @click="loadModels">重试</button>
          </p>
          <p v-else-if="draft.reference && selectedModel && !selectedModel.supports_reference" class="inline-message" role="status">当前模型只支持文生图。请切换模型或移除参考图。</p>

          <button class="button primary generate-button" type="submit" :disabled="busy || !ready || (session.user !== null && !models.length)">
            <IconLoader2 v-if="busy" class="spinner" aria-hidden="true" />
            <IconSparkles v-else aria-hidden="true" />
            {{ busy ? '正在提交…' : session.user ? `生成 ${draft.count} 张图片` : '登录后生成' }}
          </button>
        </div>
      </form>

      <section class="generation-stage work-panel" aria-labelledby="result-title" :aria-busy="detailLoading">
        <div class="panel-heading">
          <div class="stage-title">
            <h2 id="result-title"><IconPhoto aria-hidden="true" /> 生成结果</h2>
            <JobStatus v-if="job" :status="job.status" aria-live="polite" />
          </div>
          <a v-if="image" class="button secondary small" :href="image.download_url" download><IconDownload /> 下载原图</a>
        </div>

        <div class="stage-body">
          <button v-if="image" :key="image.id" type="button" class="result-image reveal-result" aria-label="放大预览生成图片" @click="preview = image">
            <img :src="image.url" alt="AI 生成结果">
            <span class="zoom-indicator"><IconMaximize aria-hidden="true" /></span>
          </button>
          <div v-else class="stage-state" :class="{ 'stage-ready': !selectedId }" aria-live="polite">
            <template v-if="detailLoading || (job && pending(job))">
              <IconLoader2 class="spinner state-icon" aria-hidden="true" />
              <p>{{ detailLoading ? '正在读取创作' : job?.status === 'queued' ? '任务已进入队列' : '正在生成图片' }}</p>
            </template>
            <template v-else-if="job?.status === 'failed' || job?.status === 'uncertain'">
              <IconAlertCircle class="state-icon" aria-hidden="true" />
              <p>{{ job.error || (job.status === 'uncertain' ? '生成结果待确认' : '生成失败，可以调整设置后再次提交。') }}</p>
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
              <p>{{ detailError || (session.user ? '图片可能已经过期或被清理。' : '登录后查看你的创作记录。') }}</p>
              <button v-if="!session.user" class="button outline" type="button" @click="requireAccount">登录后查看</button>
            </template>
          </div>

          <div v-if="job" class="result-meta">
            <span>{{ formatDate(job.created_at) }} · {{ job.model_name }} · {{ formatSize(job.size) }}</span>
            <button class="text-button" type="button" @click="usePrompt(job.prompt)"><IconCopy /> 复用提示词</button>
          </div>
          <div v-if="job" class="result-facts">
            <span>{{ job.has_reference ? '参考图生成' : '文生图' }}</span>
            <span>{{ job.images.length }} / {{ job.count }} 张已生成</span>
            <span v-if="job.background && job.background !== 'auto'">{{ backgroundLabels[job.background] }}</span>
            <span v-if="job.quality && job.quality !== 'auto'">{{ qualityLabels[job.quality] }}</span>
            <span v-if="job.duration_seconds != null">{{ Math.round(job.duration_seconds) }} 秒</span>
            <span v-if="job.expires_at">保留至 {{ formatDate(job.expires_at) }}</span>
          </div>
          <div v-if="job && job.images.length > 1" class="image-strip" aria-label="本次生成的全部图片">
            <button v-for="(result, index) in job.images" :key="result.id" type="button" :aria-pressed="index === selectedIndex" :aria-label="`查看第 ${index + 1} 张图片`" @click="selectedIndex = index">
              <img :src="result.url" alt="" loading="lazy">
            </button>
          </div>
        </div>
      </section>
    </div>

    <section class="recent-creations" aria-labelledby="recent-title">
      <div class="recent-heading">
        <h2 id="recent-title"><IconHistory aria-hidden="true" /> 最近创作</h2>
        <div class="button-row">
          <RouterLink v-if="session.user" class="text-button" :to="{ name: 'history' }">全部记录</RouterLink>
          <button class="icon-button" type="button" :aria-label="railOpen ? '收起最近创作' : '展开最近创作'" :aria-expanded="railOpen" aria-controls="recent-jobs" @click="railOpen = !railOpen">
            <IconChevronDown :class="{ 'chevron-up': railOpen }" />
          </button>
        </div>
      </div>
      <Transition name="panel-reveal">
      <div v-show="railOpen" id="recent-jobs" class="recent-body">
        <div v-if="recent.length" class="recent-list">
          <RouterLink v-for="item in recent" :key="item.id" :to="{ name: 'workspace', params: { id: item.id } }" :class="{ selected: selectedId === item.id }" :aria-current="selectedId === item.id ? 'page' : undefined" :title="item.prompt">
            <span class="recent-thumb">
              <img v-if="item.images[0]" :src="item.images[0].url" alt="" loading="lazy">
              <IconLoader2 v-else-if="pending(item)" class="spinner" aria-hidden="true" />
              <IconPhoto v-else aria-hidden="true" />
            </span>
            <span class="recent-text"><strong>{{ item.prompt }}</strong><span>{{ formatDate(item.created_at) }}</span></span>
          </RouterLink>
        </div>
        <p v-else class="rail-empty">生成后的图片会出现在这里，保留 7 天。</p>
      </div>
      </Transition>
    </section>
    <DrawingSettings v-if="settingsOpen" :value="{ model: draft.model, size: draft.size, count: draft.count, quality: draft.quality, background: draft.background }"
      :models="models" :remaining="session.quota?.remaining ?? null" :has-reference="!!draft.reference" @close="settingsOpen = false" @apply="applySettings" />
    <ImageViewer :url="preview?.url || null" :download="preview?.download_url" label="生成图片" @close="preview = null" />
  </section>
</template>


<style scoped>
.drawing-settings-trigger { display: flex; align-items: center; gap: 12px; width: 100%; min-width: 0; padding: 14px; border: 1px solid var(--line); border-radius: 14px; background: #fff; color: var(--ink); text-align: left; cursor: pointer; transition: border-color .18s, background-color .18s; }
.drawing-settings-trigger:hover:not(:disabled) { border-color: #c5d8f1; background: var(--panel); }
.drawing-settings-trigger:focus-visible { outline: 2px solid var(--blue); outline-offset: 3px; }
.drawing-settings-trigger:disabled { opacity: .55; cursor: not-allowed; }
.settings-trigger-icon { display: grid; place-items: center; width: 34px; height: 34px; flex: none; color: var(--muted); border-radius: 11px; background: var(--panel); }
.settings-trigger-icon svg { width: 19px; height: 19px; }
.settings-trigger-copy { display: grid; gap: 5px; min-width: 0; flex: 1; }
.settings-trigger-copy > span:first-child { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.settings-trigger-copy strong { font-size: 13px; font-weight: 650; }
.settings-trigger-copy small { max-width: 190px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--muted); font-size: 10px; }
.settings-trigger-copy > span:last-child { color: var(--muted); font-size: 11px; line-height: 1.6; }
.settings-trigger-arrow { width: 16px; height: 16px; flex: none; color: var(--muted); }
@media (prefers-reduced-motion: reduce) { .drawing-settings-trigger { transition: none; } }
</style>
