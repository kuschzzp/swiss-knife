<script setup lang="ts">
/**
 * 传统提示词模板列表：按分类浏览示例，并明确提示套用时将替换草稿。
 * 后台维护的模板与新的参数化灵感库分别保留入口，避免已有模板链接失效。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  IconArrowRight,
  IconCheck,
  IconLayersIntersect,
  IconLoader2,
  IconPhoto,
  IconPhotoPlus,
} from '@tabler/icons-vue'
import { api } from '../api'
import type { PromptTemplate } from '../api'
import { useStudio } from '../studio'
import MarkdownContent from '../components/MarkdownContent.vue'

const router = useRouter()
const { session, ready, draft, applyTemplate, requireAccount } = useStudio()
const templates = ref<PromptTemplate[]>([])
const category = ref('')
const selected = ref<PromptTemplate | null>(null)
const busy = ref(false)
const error = ref('')
const unavailableCovers = ref(new Set<string>())
const categories = computed(() => [
  ...new Set(templates.value.map((template) => template.category).filter(Boolean)),
])
const visibleTemplates = computed(() =>
  templates.value.filter((template) => !category.value || template.category === category.value),
)
const overwritesDraft = computed(
  () => !!draft.prompt.trim() && draft.prompt.trim() !== selected.value?.prompt.trim(),
)

function hasCover(template: PromptTemplate) {
  return Boolean(
    template.example_image_url && !unavailableCovers.value.has(template.example_image_url),
  )
}

function hideCover(template: PromptTemplate) {
  if (template.example_image_url) unavailableCovers.value.add(template.example_image_url)
}

/** 读取当前账号可见模板，同时修正已失效的分类与选择。 */
async function load() {
  busy.value = true
  error.value = ''
  try {
    templates.value = await api<PromptTemplate[]>('templates/')
    unavailableCovers.value.clear()
    if (!categories.value.includes(category.value)) category.value = ''
    selected.value =
      visibleTemplates.value.find((template) => template.id === selected.value?.id) ||
      visibleTemplates.value[0] ||
      null
  } catch (cause) {
    error.value = (cause as Error).message
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  if (session.value.user) void load()
})
watch(
  () => session.value.user,
  (user) => {
    if (user) void load()
    else templates.value = []
  },
)
watch(category, () => {
  selected.value = visibleTemplates.value[0] || null
})

async function apply() {
  if (!selected.value) return
  applyTemplate(selected.value)
  await router.push({ name: 'workspace', params: { id: '' } })
}
</script>

<template>
  <section class="content-page page-section" aria-labelledby="templates-title">
    <h1 id="templates-title" class="sr-only">提示词模板</h1>
    <div v-if="!ready || busy" class="page-state" role="status">
      <IconLoader2 class="spinner" /> 正在加载模板
    </div>
    <div v-else-if="!session.user" class="page-state">
      <IconLayersIntersect />
      <p>登录后浏览和使用提示词模板。</p>
      <button class="button outline" type="button" @click="requireAccount">登录</button>
    </div>
    <div v-else-if="error" class="page-state" role="alert">
      {{ error }} <button class="button outline" type="button" @click="load">重新加载</button>
    </div>
    <div v-else-if="!templates.length" class="page-state">
      <IconLayersIntersect />
      <p>暂时没有可用模板。</p>
    </div>
    <template v-else>
      <div class="category-bar" role="group" aria-label="模板分类">
        <button
          class="category-button"
          type="button"
          :aria-pressed="category === ''"
          @click="category = ''"
        >
          全部
        </button>
        <button
          v-for="name in categories"
          :key="name"
          class="category-button"
          type="button"
          :aria-pressed="category === name"
          @click="category = name"
        >
          {{ name }}
        </button>
        <span class="catalog-count">{{ visibleTemplates.length }} 个模板</span>
      </div>
      <div class="templates-layout">
        <div class="template-grid">
          <button
            v-for="(template, index) in visibleTemplates"
            :key="template.id"
            type="button"
            class="template-card catalog-entry"
            :style="{ '--entry-delay': `${Math.min(index, 7) * 35}ms` }"
            :aria-pressed="selected?.id === template.id"
            @click="selected = template"
          >
            <span class="template-card-image">
              <img
                v-if="hasCover(template)"
                :src="template.example_image_url || undefined"
                :alt="`${template.name}的示例图`"
                loading="lazy"
                @error="hideCover(template)"
              />
              <span v-else class="template-no-cover"
                ><IconPhoto aria-hidden="true" /><span>未上传示例图</span></span
              >
              <span v-if="template.category" class="template-card-tag">{{
                template.category
              }}</span>
              <span v-if="selected?.id === template.id" class="template-card-selected"
                ><IconCheck aria-hidden="true"
              /></span>
            </span>
            <span class="template-card-body">
              <strong>{{ template.name }}</strong>
              <IconPhotoPlus v-if="template.requires_reference" aria-label="需要参考图" />
            </span>
          </button>
        </div>
        <aside v-if="selected" class="template-detail work-panel" aria-label="模板预览">
          <div class="panel-heading">
            <h2><IconLayersIntersect aria-hidden="true" /> 模板详情</h2>
          </div>
          <div :key="selected.id" class="template-detail-body reveal-result">
            <div class="template-detail-identity">
              <h3>{{ selected.name }}</h3>
              <span class="option-chip">{{ selected.category }}</span>
            </div>
            <img
              v-if="hasCover(selected)"
              class="template-detail-cover"
              :src="selected.example_image_url || undefined"
              :alt="`${selected.name}的示例图`"
              @error="hideCover(selected)"
            />
            <div class="template-prompt"><MarkdownContent :content="selected.prompt" /></div>
            <p v-if="selected.requires_reference" class="template-reference">
              <IconPhotoPlus aria-hidden="true" /> 使用此模板需要上传参考图。
            </p>
            <p v-if="overwritesDraft" class="inline-message">
              套用模板会替换工作台里尚未提交的提示词。
            </p>
            <button class="button primary" type="button" @click="apply">
              {{ overwritesDraft ? '替换提示词并使用' : '使用此模板' }}
              <IconArrowRight aria-hidden="true" />
            </button>
          </div>
        </aside>
      </div>
    </template>
  </section>
</template>
