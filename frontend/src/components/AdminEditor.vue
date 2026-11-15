<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import {
  IconAlertTriangle,
  IconPhotoPlus,
  IconSettings,
  IconTrash,
  IconX,
} from "@tabler/icons-vue";
import { adminApi } from "../admin-api";
import type {
  AdminChannel,
  AdminEditorSelection,
  AdminTemplate,
  ChannelInput,
  TemplateInput,
} from "../admin-api";
import StudioCheck from "./StudioCheck.vue";
import ChannelFields from "../features/admin/components/ChannelFields.vue";
import PromptEditor from "./PromptEditor.vue";

const props = defineProps<{
  selection: AdminEditorSelection;
  channels?: AdminChannel[];
}>();
const emit = defineEmits<{
  close: [];
  saved: [message: string, record?: AdminChannel | AdminTemplate];
  failed: [error: unknown];
}>();
const dialog = ref<HTMLDialogElement>();
const fileInput = ref<HTMLInputElement>();
const promptEditor = ref<InstanceType<typeof PromptEditor>>();
const busy = ref(false);
const error = ref("");
const selectedFile = ref<File | null>(null);
const localPreview = ref("");
const removeExample = ref(false);
const savedRecord = ref<AdminChannel | AdminTemplate | null>(
  props.selection.item,
);
let opener: HTMLElement | null = null;
let live = true;
const label = computed(() =>
  props.selection.section === "channels" ? "渠道" : "模板",
);
const title = computed(
  () =>
    `${props.selection.removing ? "删除" : props.selection.item ? "编辑" : "新增"}${label.value}`,
);
const channelItem =
  props.selection.section === "channels" ? props.selection.item : null;
const templateItem =
  props.selection.section === "templates" ? props.selection.item : null;
const channel = ref<ChannelInput>({
  name: channelItem?.name ?? "",
  protocol: channelItem?.protocol ?? "openai",
  base_url: channelItem?.base_url ?? "",
  priority: channelItem?.priority ?? 0,
  api_key: "",
  reference_field: channelItem?.reference_field ?? "image",
  enabled: channelItem?.enabled ?? true,
});
const template = ref<TemplateInput>({
  name: templateItem?.name ?? "",
  category: templateItem?.category ?? "",
  prompt: templateItem?.prompt ?? "",
  requires_reference: templateItem?.requires_reference ?? false,
  enabled: templateItem?.enabled ?? true,
  order: templateItem?.order ?? 0,
});
const exampleUrl = computed(
  () =>
    localPreview.value ||
    (removeExample.value
      ? null
      : (savedRecord.value as AdminTemplate | null)?.example_image_url),
);

function chooseFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  if (!file) return;
  if (
    !["image/png", "image/jpeg", "image/webp"].includes(file.type) ||
    file.size > 10 * 1024 * 1024
  ) {
    error.value = "请选择不超过 10 MB 的 PNG、JPEG 或 WebP 图片。";
    return;
  }
  if (localPreview.value) URL.revokeObjectURL(localPreview.value);
  selectedFile.value = file;
  localPreview.value = URL.createObjectURL(file);
  removeExample.value = false;
  error.value = "";
}
function clearImage() {
  if (localPreview.value) URL.revokeObjectURL(localPreview.value);
  localPreview.value = "";
  selectedFile.value = null;
  removeExample.value = true;
}
function close() {
  if (!busy.value) emit("close");
}
async function submit(event: SubmitEvent) {
  if (busy.value) return;
  error.value = "";
  const { section, removing } = props.selection;
  const invalid = (
    event.currentTarget as HTMLFormElement
  ).querySelector<HTMLInputElement>("input:invalid");
  if (!removing && invalid) {
    error.value =
      invalid.type === "number"
        ? "请检查数值范围并填写整数。"
        : invalid.validity.typeMismatch
          ? "请输入有效的 API 基础地址。"
          : "请填写必填字段。";
    invalid.focus();
    return;
  }
  if (!removing && section === "templates" && !template.value.prompt.trim()) {
    error.value = "请输入模板提示词。";
    promptEditor.value?.focus();
    return;
  }
  busy.value = true;
  try {
    if (removing && savedRecord.value) {
      await adminApi(`${section}/${savedRecord.value.id}/`, "DELETE");
      if (live) emit("saved", `已删除${label.value}。`);
      return;
    }
    const body =
      section === "channels"
        ? {
            ...channel.value,
            name: channel.value.name.trim(),
            base_url: channel.value.base_url.trim(),
            api_key: channel.value.api_key.trim(),
          }
        : {
            ...template.value,
            name: template.value.name.trim(),
            category: template.value.category.trim(),
            prompt: template.value.prompt.trim(),
          };
    const saved = await adminApi<AdminChannel | AdminTemplate>(
      savedRecord.value ? `${section}/${savedRecord.value.id}/` : `${section}/`,
      savedRecord.value ? "PUT" : "POST",
      body,
    );
    savedRecord.value = saved;
    if (section === "templates" && selectedFile.value) {
      const upload = new FormData();
      upload.append("image", selectedFile.value);
      savedRecord.value = await adminApi<AdminTemplate>(
        `templates/${saved.id}/example/`,
        "POST",
        upload,
      );
    } else if (
      section === "templates" &&
      removeExample.value &&
      (saved as AdminTemplate).example_image_url
    ) {
      savedRecord.value = await adminApi<AdminTemplate>(
        `templates/${saved.id}/example/`,
        "DELETE",
      );
    }
    if (live) emit("saved", `已保存${label.value}。`, savedRecord.value);
  } catch (cause) {
    if (live) {
      const message =
        cause instanceof Error ? cause.message : "操作未完成，请重试。";
      error.value =
        selectedFile.value && savedRecord.value
          ? `模板内容已保存，示例图未保存。${message} 可以再次保存重试。`
          : message;
      emit("failed", cause);
    }
  } finally {
    if (live) busy.value = false;
  }
}
onMounted(() => {
  opener = document.activeElement as HTMLElement;
  dialog.value?.showModal();
});
onUnmounted(() => {
  live = false;
  dialog.value?.close();
  if (localPreview.value) URL.revokeObjectURL(localPreview.value);
  if (opener?.isConnected) opener.focus();
});
</script>

<template>
  <dialog
    ref="dialog"
    class="admin-dialog"
    :class="{
      'admin-template-dialog':
        selection.section === 'templates' && !selection.removing,
    }"
    aria-labelledby="admin-dialog-title"
    @cancel.prevent="close"
  >
    <form class="admin-dialog-layout" novalidate @submit.prevent="submit">
      <header class="admin-dialog-header">
        <div class="admin-dialog-title">
          <span
            class="admin-symbol"
            :data-tone="selection.removing ? 'rose' : 'blue'"
            ><component
              :is="selection.removing ? IconAlertTriangle : IconSettings"
          /></span>
          <h2 id="admin-dialog-title">{{ title }}</h2>
        </div>
        <button
          class="admin-icon-button"
          type="button"
          aria-label="关闭"
          :disabled="busy"
          @click="close"
        >
          <IconX />
        </button>
      </header>
      <div class="admin-dialog-body">
        <div v-if="selection.removing" class="admin-delete-message">
          <p>确定删除「{{ selection.item?.name }}」？</p>
          <p v-if="selection.section === 'channels'">
            请先移除该渠道关联的模型。停用渠道可保留模型配置。
          </p>
          <p v-else>模板和示例图将从模板库中移除。</p>
        </div>
        <fieldset v-else class="admin-form-fields" :disabled="busy">
          <ChannelFields v-if="selection.section === 'channels'" v-model="channel" :item="channelItem" :busy="busy" />
          <template v-else>
            <div class="admin-template-form-main admin-field-wide">
              <div class="admin-template-fields">
                <div class="admin-form-fields">
                  <label
                    >模板名称<input
                      v-model="template.name"
                      required
                      maxlength="100"
                      placeholder="例如 产品陈列"
                      autofocus /></label
                  ><label
                    >分类<input
                      v-model="template.category"
                      required
                      maxlength="60"
                      placeholder="例如 商品"
                  /></label>
                </div>
                <PromptEditor
                  id="admin-template-prompt"
                  ref="promptEditor"
                  v-model="template.prompt"
                  label="模板提示词"
                  placeholder="用 Markdown 组织主体、风格、构图与细节要求…"
                  :disabled="busy"
                  :min-height="340"
                />
              </div>
              <aside class="admin-template-cover-editor">
                <span class="admin-field-label">示例图</span
                ><button
                  class="admin-cover-upload"
                  type="button"
                  :disabled="busy"
                  @click="fileInput?.click()"
                >
                  <img
                    v-if="exampleUrl"
                    :src="exampleUrl"
                    alt="模板示例图预览"
                  /><span v-else
                    ><IconPhotoPlus /><strong>上传示例图</strong
                    ><small>PNG / JPEG / WebP · 10 MB 内</small></span
                  ><span v-if="exampleUrl" class="admin-cover-change"
                    >更换示例图</span
                  ></button
                ><input
                  ref="fileInput"
                  class="file-input"
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  aria-label="上传模板示例图"
                  @change="chooseFile"
                /><button
                  v-if="exampleUrl"
                  class="admin-button"
                  type="button"
                  :disabled="busy"
                  @click="clearImage"
                >
                  <IconTrash /> 移除示例图
                </button>
                <p class="admin-form-hint">
                  未上传示例图时，前台显示空白封面占位。
                </p>
              </aside>
            </div>
            <label
              >显示顺序<input
                v-model.number="template.order"
                type="number"
                min="0"
                max="2147483647"
                step="1"
                required
            /></label>
            <div class="admin-checks">
              <StudioCheck v-model="template.enabled" :disabled="busy"
                >启用模板</StudioCheck
              ><StudioCheck
                v-model="template.requires_reference"
                :disabled="busy"
                >需要参考图</StudioCheck
              >
            </div>
          </template>
        </fieldset>
        <p
          v-if="error"
          class="admin-feedback admin-feedback-error"
          role="alert"
        >
          {{ error }}
        </p>
      </div>
      <footer class="admin-dialog-footer">
        <button
          class="admin-button"
          type="button"
          :disabled="busy"
          :autofocus="selection.removing"
          @click="close"
        >
          取消</button
        ><button
          class="admin-button"
          :class="
            selection.removing ? 'admin-button-danger' : 'admin-button-primary'
          "
          :disabled="busy"
          type="submit"
        >
          {{
            busy
              ? "处理中…"
              : selection.removing
                ? "确认删除"
                : selection.section === "channels"
                  ? "保存并管理模型"
                  : "保存模板"
          }}
        </button>
      </footer>
    </form>
  </dialog>
</template>
