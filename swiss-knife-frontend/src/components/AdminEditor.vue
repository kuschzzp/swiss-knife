<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'
import StudioDialog from './StudioDialog.vue'

/** 渠道配置工作台与模板编辑弹窗入口。 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { IconAlertTriangle, IconPhotoPlus, IconSettings, IconTrash } from '@tabler/icons-vue'
import { adminApi } from '../admin-api'
import type { AdminChannel, AdminEditorSelection, AdminTemplate, TemplateInput } from '../admin-api'
import StudioCheck from './StudioCheck.vue'
import StudioToggle from './StudioToggle.vue'
import PromptEditor from './PromptEditor.vue'
import ChannelEditorDrawer from '../features/admin/components/ChannelEditorDrawer.vue'
import { useObjectUrl } from '../shared/useObjectUrl'
import { fieldRule, integerError, textError } from '../shared/form'
import type { StudioFormHandle } from '../shared/form'
import { MAX_PROMPT_LENGTH } from '../domain/prompt'

const props = defineProps<{
  selection: AdminEditorSelection
  channels?: AdminChannel[]
}>()
const emit = defineEmits<{
  close: []
  saved: [message: string, record?: AdminChannel | AdminTemplate]
  failed: [error: unknown]
}>()
const visible = ref(false)
const fileInput = ref<HTMLInputElement>()
const form = ref<StudioFormHandle>()
const rules = {
  name: fieldRule((value) => textError(value, '模板名称', 100)),
  category: fieldRule((value) => textError(value, '分类', 60)),
  prompt: fieldRule((value) => textError(value, '模板提示词', MAX_PROMPT_LENGTH)),
  order: fieldRule((value) => integerError(value, '显示顺序', 0, 2147483647)),
}
const busy = ref(false)
const error = ref('')
const selectedFile = ref<File | null>(null)
const localPreview = useObjectUrl(selectedFile)
const removeExample = ref(false)
const savedRecord = ref<AdminChannel | AdminTemplate | null>(props.selection.item)
let opener: HTMLElement | null = null
let live = true
const label = computed(() => (props.selection.section === 'channels' ? '渠道' : '模板'))
const title = computed(
  () =>
    `${props.selection.removing ? '删除' : props.selection.item ? '编辑' : '新增'}${label.value}`,
)
const channelItem = props.selection.section === 'channels' ? props.selection.item : null
const templateItem = props.selection.section === 'templates' ? props.selection.item : null
const template = ref<TemplateInput>({
  name: templateItem?.name ?? '',
  category: templateItem?.category ?? '',
  prompt: templateItem?.prompt ?? '',
  requires_reference: templateItem?.requires_reference ?? false,
  enabled: templateItem?.enabled ?? true,
  order: templateItem?.order ?? 0,
})
const exampleUrl = computed(
  () =>
    localPreview.value ||
    (removeExample.value ? null : (savedRecord.value as AdminTemplate | null)?.example_image_url),
)
const canRemoveExample = computed(() => !!exampleUrl.value && !exampleUrl.value.includes('/media/'))

/** 临时示例图只在本次编辑会话中预览，保存成功后由后端返回持久地址。 */
function chooseFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (
    !['image/png', 'image/jpeg', 'image/webp'].includes(file.type) ||
    file.size > 10 * 1024 * 1024
  ) {
    error.value = '请选择不超过 10 MB 的 PNG、JPEG 或 WebP 图片。'
    return
  }
  selectedFile.value = file
  removeExample.value = false
  error.value = ''
}
/** 区分移除已保存示例与清空尚未上传的文件，提交时明确表达删除意图。 */
function clearImage() {
  selectedFile.value = null
  removeExample.value = true
}
function close() {
  if (!busy.value) emit('close')
}
/** 表单分阶段保存；文件上传失败保留已保存的记录，重试不重复创建渠道或模板。 */
async function submit() {
  if (busy.value) return
  error.value = ''
  const { section, removing } = props.selection
  if (!removing && !(await form.value?.validate())) return
  if (busy.value) return
  busy.value = true
  try {
    if (removing && savedRecord.value) {
      await adminApi(`${section}/${savedRecord.value.id}/`, 'DELETE')
      if (live) emit('saved', `已删除${label.value}。`)
      return
    }
    const body = {
      ...template.value,
      name: template.value.name.trim(),
      category: template.value.category.trim(),
      prompt: template.value.prompt.trim(),
    }
    const saved = await adminApi<AdminChannel | AdminTemplate>(
      savedRecord.value ? `${section}/${savedRecord.value.id}/` : `${section}/`,
      savedRecord.value ? 'PUT' : 'POST',
      body,
    )
    savedRecord.value = saved
    if (section === 'templates' && selectedFile.value) {
      const upload = new FormData()
      upload.append('image', selectedFile.value)
      savedRecord.value = await adminApi<AdminTemplate>(
        `templates/${saved.id}/example/`,
        'POST',
        upload,
      )
    } else if (
      section === 'templates' &&
      removeExample.value &&
      (saved as AdminTemplate).example_image_url
    ) {
      savedRecord.value = await adminApi<AdminTemplate>(`templates/${saved.id}/example/`, 'DELETE')
    }
    if (live) emit('saved', `已保存${label.value}。`, savedRecord.value)
  } catch (cause) {
    if (live) {
      const message = cause instanceof Error ? cause.message : '操作未完成，请重试。'
      error.value =
        selectedFile.value && savedRecord.value
          ? `模板内容已保存，示例图未保存。${message} 可以再次保存重试。`
          : message
      emit('failed', cause)
    }
  } finally {
    if (live) busy.value = false
  }
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  visible.value = true
})
onUnmounted(() => {
  live = false
  if (opener?.isConnected) opener.focus()
})

useErrorToast(error)
</script>

<template>
  <ChannelEditorDrawer
    v-if="selection.section === 'channels' && !selection.removing"
    :item="channelItem"
    @close="emit('close')"
    @saved="emit('saved', $event)"
  />
  <StudioDialog
    append-to-body
    v-else
    v-model="visible"
    class="admin-template-editor"
    :width="selection.section === 'templates' && !selection.removing ? '1060px' : '600px'"
    align-center
    :close-on-click-modal="false"
    :close-on-press-escape="!busy"
    :show-close="!busy"
    :class="{
      'admin-template-dialog': selection.section === 'templates' && !selection.removing,
    }"
    aria-labelledby="admin-dialog-title"
    @close="close"
  >
    <template #header>
      <div class="admin-dialog-title">
        <span class="admin-symbol" :data-tone="selection.removing ? 'rose' : 'blue'"
          ><component :is="selection.removing ? IconAlertTriangle : IconSettings"
        /></span>
        <h2 id="admin-dialog-title">{{ title }}</h2>
      </div>
    </template>
    <StudioForm
      ref="form"
      id="admin-template-form"
      :model="template"
      :rules="rules"
      :disabled="busy"
      @submit="submit"
    >
      <div class="admin-dialog-body">
        <div v-if="selection.removing" class="admin-delete-message">
          <p>确定删除「{{ selection.item?.name }}」？</p>
          <p v-if="selection.section === 'channels'">
            将同时删除该渠道的密钥和全部本地模型配置，历史生成记录与图片会保留。有待处理任务时需等待任务结束后再删除。此操作无法撤销。
          </p>
          <p v-else>模板和示例图将从模板库中移除。</p>
        </div>
        <p v-if="!selection.removing" class="admin-dialog-description">
          保存可复用的创作提示词，并用示例图展示预期效果。
        </p>
        <fieldset v-if="!selection.removing" class="admin-form-fields" :disabled="busy">
          <div class="admin-template-form-main admin-field-wide">
            <div class="admin-template-fields">
              <div class="admin-form-fields">
                <ElFormItem label="模板名称" prop="name"
                  ><ElInput
                    v-model="template.name"
                    required
                    maxlength="100"
                    placeholder="例如 产品陈列"
                    autofocus /></ElFormItem
                ><ElFormItem label="分类" prop="category"
                  ><ElInput
                    v-model="template.category"
                    required
                    maxlength="60"
                    placeholder="例如 商品"
                /></ElFormItem>
              </div>
              <ElFormItem prop="prompt"
                ><PromptEditor
                  id="admin-template-prompt"
                  v-model="template.prompt"
                  label="模板提示词"
                  placeholder="用 Markdown 组织主体、风格、构图与细节要求…"
                  :disabled="busy"
                  :min-height="340"
                />
              </ElFormItem>
            </div>
            <aside class="admin-template-cover-editor">
              <span class="admin-field-label">示例图</span
              ><ElButton
                link
                class="studio-action admin-cover-upload"
                :disabled="busy"
                @click="fileInput?.click()"
              >
                <img v-if="exampleUrl" :src="exampleUrl" alt="模板示例图预览" /><span v-else
                  ><IconPhotoPlus /><strong>上传示例图</strong
                  ><small>PNG / JPEG / WebP · 10 MB 内</small></span
                ><span v-if="exampleUrl" class="admin-cover-change">更换示例图</span></ElButton
              ><input
                ref="fileInput"
                class="file-input"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                aria-label="上传模板示例图"
                @change="chooseFile"
              /><ElButton v-if="canRemoveExample" :disabled="busy" @click="clearImage">
                <IconTrash /> 移除示例图
              </ElButton>
              <p v-if="templateItem?.source_job_id" class="admin-help">
                任务转存的生成图与参考图长期保留；更换示例图只调整封面，移除自定义示例图后恢复原始封面。
              </p>
            </aside>
          </div>
          <ElFormItem label="显示顺序" prop="order"
            ><ElInput
              v-model.number="template.order"
              type="number"
              min="0"
              max="2147483647"
              step="1"
              required
          /></ElFormItem>
          <div class="admin-checks">
            <StudioToggle v-model="template.enabled" :disabled="busy">启用模板</StudioToggle
            ><StudioCheck v-model="template.requires_reference" :disabled="busy"
              >建议使用参考图</StudioCheck
            >
          </div>
        </fieldset>
      </div>
    </StudioForm>
    <template #footer>
      <ElButton :disabled="busy" :autofocus="selection.removing" @click="close"> 取消</ElButton>
      <ElButton
        :type="selection.removing ? 'danger' : 'primary'"
        :loading="busy"
        native-type="submit"
        form="admin-template-form"
      >
        {{ busy ? '处理中…' : selection.removing ? '确认删除' : '保存模板' }}
      </ElButton>
    </template>
  </StudioDialog>
</template>

<style>
.admin-template-editor .admin-dialog-body {
  padding: 0;
}
.admin-template-editor .admin-dialog-description {
  color: var(--muted);
  margin-bottom: 22px;
}
.admin-template-editor .admin-template-form-main {
  min-width: 0;
}
.admin-template-editor .admin-cover-upload {
  width: 100%;
}
</style>
