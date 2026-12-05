<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/**
 * 提示词编辑器：普通文本为唯一数据源，预览通过安全 Markdown 组件生成。
 * 格式工具只插入标记并维护选择区，不执行模板表达式，也不创建第二份提示词状态。
 */
import { computed, nextTick, ref, useId } from 'vue'
import {
  IconArrowsDiagonal,
  IconArrowsDiagonalMinimize,
  IconBold,
  IconCode,
  IconH2,
  IconItalic,
  IconList,
  IconListNumbers,
  IconQuote,
} from '@tabler/icons-vue'
import MarkdownContent from './MarkdownContent.vue'
import { MAX_PROMPT_LENGTH } from '../domain/prompt'

const props = withDefaults(
  defineProps<{
    modelValue: string
    id?: string
    label?: string
    placeholder?: string
    disabled?: boolean
    maxLength?: number
    minHeight?: number
    compact?: boolean
  }>(),
  {
    label: '提示词',
    placeholder: '描述主体、构图、光线和细节，支持 Markdown…',
    maxLength: MAX_PROMPT_LENGTH,
    minHeight: 280,
    compact: false,
  },
)
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const uid = useId()
const editorId = computed(() => props.id || `prompt-editor-${uid}`)
const textarea = ref<HTMLTextAreaElement>()
const mode = ref<'write' | 'preview'>('write')
const expanded = ref(false)
// 创作台默认把格式操作折叠，展开后仍使用同一份编辑内容和键盘契约。
const toolbarOpen = ref(false)
const notice = ref('')
const tools = [
  {
    name: '二级标题',
    icon: IconH2,
    before: '## ',
    after: '',
    sample: '画面要求',
    line: true,
  },
  {
    name: '加粗',
    icon: IconBold,
    before: '**',
    after: '**',
    sample: '重点',
    line: false,
  },
  {
    name: '斜体',
    icon: IconItalic,
    before: '*',
    after: '*',
    sample: '描述',
    line: false,
  },
  {
    name: '无序列表',
    icon: IconList,
    before: '- ',
    after: '',
    sample: '构图要求',
    line: true,
  },
  {
    name: '有序列表',
    icon: IconListNumbers,
    before: '1. ',
    after: '',
    sample: '第一项要求',
    line: true,
  },
  {
    name: '引用',
    icon: IconQuote,
    before: '> ',
    after: '',
    sample: '参考说明',
    line: true,
  },
  {
    name: '代码片段',
    icon: IconCode,
    before: '`',
    after: '`',
    sample: '细节',
    line: false,
  },
]

function input(event: Event) {
  notice.value = ''
  emit('update:modelValue', (event.target as HTMLTextAreaElement).value)
}

/** 保留选区并插入Markdown标记；超长时拒绝修改，确认后再恢复光标选择区。 */
async function format(tool: (typeof tools)[number]) {
  if (props.disabled || mode.value !== 'write') return
  const editor = textarea.value
  if (!editor) return
  const start = editor.selectionStart
  const end = editor.selectionEnd
  const selected = props.modelValue.slice(start, end) || tool.sample
  const prefix = tool.line && start > 0 && props.modelValue[start - 1] !== '\n' ? '\n' : ''
  const content = prefix + tool.before + selected + tool.after
  const updated = props.modelValue.slice(0, start) + content + props.modelValue.slice(end)
  if (updated.length > props.maxLength) {
    notice.value = `提示词最多 ${props.maxLength} 个字符。`
    return
  }
  emit('update:modelValue', updated)
  await nextTick()
  editor.focus()
  editor.setSelectionRange(
    start + prefix.length + tool.before.length,
    start + prefix.length + tool.before.length + selected.length,
  )
}

function keyboard(event: KeyboardEvent) {
  if (!(event.metaKey || event.ctrlKey)) return
  const key = event.key.toLowerCase()
  const tool = key === 'b' ? tools[1] : key === 'i' ? tools[2] : undefined
  if (tool) {
    event.preventDefault()
    void format(tool)
  }
}

/** 提供给父级的焦点契约，先返回编写模式再定位到真正的文本输入。 */
async function focus() {
  mode.value = 'write'
  await nextTick()
  textarea.value?.focus()
}

defineExpose({ focus })

useErrorToast(notice)
</script>

<template>
  <div
    class="prompt-editor"
    :class="{
      'prompt-editor-expanded': expanded,
      'prompt-editor-disabled': disabled,
      'prompt-editor-compact': compact,
    }"
    :style="{
      '--editor-height': `${expanded ? Math.max(minHeight, 460) : minHeight}px`,
    }"
  >
    <div class="prompt-editor-heading">
      <label :for="editorId" :class="{ 'sr-only': compact }">{{ label }}</label>
      <div class="prompt-editor-tools">
        <ElButton
          link
          v-if="compact"
          class="studio-action text-button"
          :aria-expanded="toolbarOpen"
          :aria-controls="`${editorId}-toolbar`"
          @click="toolbarOpen = !toolbarOpen"
        >
          格式与预览
        </ElButton>
        <slot name="heading-extra"></slot>
      </div>
      <span class="prompt-editor-count">{{ modelValue.length }} / {{ maxLength }}</span>
      <ElButton
        v-if="compact"
        link
        class="studio-action icon-button prompt-editor-expand"
        :aria-expanded="expanded"
        :aria-label="expanded ? '收起提示词编辑区' : '展开提示词编辑区'"
        :title="expanded ? '收起编辑区' : '展开编辑区'"
        @click="expanded = !expanded"
      >
        <component
          :is="expanded ? IconArrowsDiagonalMinimize : IconArrowsDiagonal"
          aria-hidden="true"
        />
      </ElButton>
    </div>
    <div class="prompt-editor-frame">
      <div
        v-show="!compact || toolbarOpen"
        :id="`${editorId}-toolbar`"
        class="prompt-editor-toolbar"
      >
        <ElSegmented
          v-model="mode"
          size="small"
          :options="[
            { label: '编写', value: 'write' },
            { label: '预览', value: 'preview' },
          ]"
          aria-label="提示词编辑模式"
        />
        <span class="prompt-editor-format" role="group" aria-label="Markdown 格式">
          <ElButton
            text
            size="small"
            v-for="tool in tools"
            :key="tool.name"
            :aria-label="tool.name"
            :title="tool.name"
            :disabled="disabled || mode !== 'write'"
            @mousedown.prevent
            @click="format(tool)"
          >
            <component :is="tool.icon" aria-hidden="true" />
          </ElButton>
        </span>
        <ElButton
          v-if="!compact"
          link
          class="studio-action prompt-editor-expand"
          :aria-expanded="expanded"
          :aria-label="expanded ? '收起提示词编辑区' : '展开提示词编辑区'"
          @click="expanded = !expanded"
        >
          <component
            :is="expanded ? IconArrowsDiagonalMinimize : IconArrowsDiagonal"
            aria-hidden="true"
          />
        </ElButton>
      </div>
      <!-- 保留文本域原语，以维护格式工具的原生选区和光标恢复。 -->
      <textarea
        v-show="mode === 'write'"
        :id="editorId"
        ref="textarea"
        :value="modelValue"
        :placeholder="placeholder"
        :disabled="disabled"
        :maxlength="maxLength"
        spellcheck="false"
        @input="input"
        @keydown="keyboard"
      ></textarea>
      <div
        v-if="mode === 'preview'"
        class="prompt-editor-preview"
        role="region"
        :aria-label="`${label}预览`"
      >
        <MarkdownContent v-if="modelValue.trim()" :content="modelValue" />
        <span v-else class="prompt-editor-placeholder">编写内容后，在这里查看排版效果。</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.prompt-editor {
  min-width: 0;
  color: var(--ink, #18181b);
}
.prompt-editor-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 550;
}
.prompt-editor-tools {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}
.prompt-editor-count {
  color: var(--muted);
  font-size: 11px;
  font-weight: 450;
  font-variant-numeric: tabular-nums;
}
.prompt-editor-frame {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: #fff;
}
.prompt-editor-frame:focus-within {
  border-color: var(--accent);
}
.prompt-editor-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding: 7px;
  border-bottom: 1px solid var(--line);
  background: #fafafa;
}
.prompt-editor-tabs {
  display: flex;
  gap: 3px;
  margin-right: 6px;
}
.prompt-editor-toolbar button {
  display: inline-grid;
  place-items: center;
  min-width: 29px;
  min-height: 29px;
  padding: 4px 6px;
  border: 0;
  border-radius: var(--button-small-radius);
  color: #71717a;
  background: transparent;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.prompt-editor-tabs button {
  padding-inline: 9px;
  font-weight: 550;
}
.prompt-editor-toolbar button[aria-pressed='true'] {
  color: var(--accent);
  background: #fff;
  box-shadow: 0 1px 4px #21385e12;
}
.prompt-editor-toolbar button:hover:not(:disabled) {
  color: var(--accent);
  background: #f4f4f5;
}
.prompt-editor-toolbar button:focus-visible {
  outline: 2px solid var(--focus-ring);
  outline-offset: 1px;
}
.prompt-editor-toolbar button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.prompt-editor-format {
  display: inline-flex;
  gap: 1px;
  flex-wrap: wrap;
}
.prompt-editor-toolbar svg {
  width: 16px;
  height: 16px;
  flex: none;
}
.prompt-editor-toolbar .prompt-editor-expand {
  margin-left: auto;
}
.prompt-editor textarea {
  display: block;
  width: 100%;
  height: var(--editor-height);
  min-height: var(--editor-height);
  padding: 16px;
  margin: 0;
  resize: none;
  border: 0;
  border-radius: 0;
  outline: 0;
  background: #fff;
  color: inherit;
  font: inherit;
  font-size: 14px;
  line-height: 1.8;
}
.prompt-editor textarea::placeholder {
  color: #a1a1aa;
}
.prompt-editor textarea:focus-visible {
  outline: none;
}
.prompt-editor-preview {
  min-height: var(--editor-height);
  max-height: 620px;
  overflow: auto;
  padding: 16px;
}
.prompt-editor-placeholder {
  color: #a1a1aa;
  font-size: 13px;
}
.prompt-editor-disabled .prompt-editor-frame {
  background: #f7f7f8;
  opacity: 0.7;
}
.prompt-editor-notice {
  color: #a92731;
  font-size: 12px;
  margin: 7px 0 0;
}
.prompt-editor-compact .prompt-editor-heading {
  margin-bottom: 0;
  gap: 12px;
  padding: 10px 18px 0;
}
.prompt-editor-compact .prompt-editor-tools {
  margin-right: auto;
}
.prompt-editor-compact .prompt-editor-count {
  white-space: nowrap;
}
.prompt-editor-compact .prompt-editor-heading .prompt-editor-expand {
  width: 28px;
  height: 28px;
  min-height: 28px;
  flex-basis: 28px;
  color: var(--muted);
}
.prompt-editor-compact .prompt-editor-heading .text-button {
  color: var(--muted);
  font-size: 12px;
}
.prompt-editor-compact .prompt-editor-frame {
  border: 0;
  border-radius: 0;
  box-shadow: none;
}
.prompt-editor-compact .prompt-editor-toolbar {
  margin-top: 10px;
  padding-inline: 18px;
  border-top: 1px solid var(--line);
}
.prompt-editor-compact textarea {
  padding: 12px 22px 18px;
  font-size: 16px;
  line-height: 1.85;
}
.prompt-editor-compact .prompt-editor-preview {
  padding: 16px 22px;
}
.prompt-editor-compact .prompt-editor-notice {
  margin: 8px 22px;
}
@media (max-width: 520px) {
  .prompt-editor-compact .prompt-editor-heading {
    gap: 8px;
    padding-inline: 12px;
  }
  .prompt-editor-compact .prompt-editor-tools {
    gap: 10px;
  }
  .prompt-editor-compact textarea,
  .prompt-editor-compact .prompt-editor-preview {
    padding-inline: 16px;
  }
  .prompt-editor-toolbar {
    gap: 3px;
  }
  .prompt-editor-toolbar button {
    min-width: 32px;
    min-height: 34px;
  }
  .prompt-editor-tabs {
    margin-right: 0;
  }
  .prompt-editor-format {
    gap: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .prompt-editor-frame {
    transition: none;
  }
}
</style>
