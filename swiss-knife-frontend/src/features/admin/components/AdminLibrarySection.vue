<script setup lang="ts">
/** 灵感管理页面只负责表格、导入控件和编辑弹窗，事务交给专用 composable。 */
import { ref, useId } from 'vue'
import { IconSearch, IconUpload, IconPencil, IconEye, IconEyeOff } from '@tabler/icons-vue'
import { useAdminLibrary } from '../library/useAdminLibrary'
import LibraryDialog from '../../library/components/LibraryDialog.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import StudioCheck from '../../../components/StudioCheck.vue'
import PromptEditor from '../../../components/PromptEditor.vue'
const props = defineProps<{ refreshToken: number }>()
const emit = defineEmits<{ failed: [cause: unknown] }>()
const file = ref<HTMLInputElement>()
const editFormId = `library-edit-${useId()}`
const {
  data,
  loading,
  busy,
  error,
  success,
  query,
  status,
  page,
  source,
  selected,
  draft,
  search,
  toggleStatus,
  edit,
  save,
  importFile,
} = useAdminLibrary(
  () => props.refreshToken,
  (cause) => emit('failed', cause),
)
</script>
<template>
  <section class="admin-library">
    <div class="admin-section-toolbar">
      <form class="admin-search" @submit.prevent="search">
        <IconSearch /><input
          v-model="query"
          aria-label="搜索素材管理"
          placeholder="搜索标题、来源或作者"
        /><button class="admin-channel-toggle" type="submit">搜索</button>
      </form>
      <StudioSelect
        v-model="status"
        :options="[
          { value: '', label: '全部状态' },
          { value: 'published', label: '已发布' },
          { value: 'draft', label: '待审核' },
        ]"
        label="素材发布状态"
      />
    </div>
    <div class="library-import-bar">
      <div>
        <h2>从开放来源导入</h2>
        <p>上传来源适配器生成的规范化JSON。导入先进入待审核，确认作者、许可和内容后再发布。</p>
      </div>
      <StudioSelect
        v-model="source"
        :options="[
          { value: 'banana', label: 'Banana' },
          { value: 'gpt-image', label: 'GPT Image 2' },
          { value: 'youmind', label: 'YouMind' },
          { value: 'tdeh', label: 'TDEH' },
        ]"
        label="导入素材来源"
      /><button class="admin-button" type="button" :disabled="busy" @click="file?.click()">
        <IconUpload />导入JSON</button
      ><input
        ref="file"
        class="file-input"
        type="file"
        accept="application/json,.json"
        aria-label="导入规范化素材JSON"
        @change="importFile"
      />
    </div>
    <p v-if="error" class="admin-feedback admin-feedback-error" role="alert">{{ error }}</p>
    <p v-if="success" class="admin-feedback admin-feedback-success" role="status">{{ success }}</p>
    <div v-if="loading" class="admin-loading" role="status">正在读取素材…</div>
    <div v-else-if="!data?.items.length" class="admin-panel admin-empty">没有匹配的素材。</div>
    <div v-else class="admin-library-list">
      <article v-for="item in data.items" :key="item.id">
        <img v-if="item.cover_url" :src="item.cover_url" alt="" />
        <div>
          <h3>{{ item.title }}</h3>
          <p>{{ item.category }} · {{ item.source_name }} · {{ item.author || '未署名' }}</p>
          <span
            class="admin-badge"
            :data-state="item.status === 'published' ? 'succeeded' : 'queued'"
            >{{ item.status === 'published' ? '已发布' : '待审核' }}</span><small>{{
            item.license
          }}</small>
        </div>
        <footer>
          <button class="admin-button" type="button" :disabled="busy" @click="edit(item)">
            <IconPencil />编辑</button
          ><button class="admin-button" type="button" :disabled="busy" @click="toggleStatus(item)">
            <component :is="item.status === 'published' ? IconEyeOff : IconEye" />{{
              item.status === 'published' ? '撤回' : '发布'
            }}
          </button>
        </footer>
      </article>
    </div>
    <nav v-if="data && data.total > 24" class="admin-pagination" aria-label="素材管理分页">
      <span>{{ data.total }}条 · 第{{ page }}页</span
      ><button class="admin-button" type="button" :disabled="page <= 1" @click="page--">
        上一页</button
      ><button class="admin-button" type="button" :disabled="!data.next_page" @click="page++">
        下一页
      </button>
    </nav>
    <LibraryDialog v-if="selected" title="编辑灵感条目" :busy="busy" @close="selected = null"
      ><form :id="editFormId" class="library-edit-form" @submit.prevent="save">
        <label>标题<input v-model="draft.title" maxlength="180" required /></label
        ><label
          >介绍<textarea v-model="draft.description" maxlength="2000" rows="2"></textarea></label
        ><StudioSelect
          v-model="draft.category"
          :options="
            ['人像', '角色', '电商', '海报', '风景', '图像编辑'].map((value) => ({
              value,
              label: value,
            }))
          "
          label="素材类别"
        /><PromptEditor v-model="draft.prompt" label="模板提示词" :min-height="200" />
        <fieldset>
          <legend>可填字段</legend>
          <div v-for="(field, index) in draft.fields" :key="index" class="library-field-editor">
            <label>变量名<input v-model="field.key" maxlength="60" required /></label
            ><label>显示名称<input v-model="field.label" maxlength="100" required /></label
            ><label>默认内容<input v-model="field.default" maxlength="1000" /></label
            ><StudioCheck
              :model-value="!!field.required"
              @update:model-value="field.required = $event"
              >必填</StudioCheck
            >
          </div>
          <button
            class="admin-button"
            type="button"
            :disabled="draft.fields.length >= 24"
            @click="
              draft.fields.push({ key: '', label: '', type: 'text', default: '', required: false })
            "
          >
            新增字段
          </button>
        </fieldset>
        <p class="admin-form-hint">
          作者：{{ selected.author }} · 来源：{{ selected.source_name }}。编辑后仍保留原始来源信息。
        </p>
        <p v-if="error" class="admin-feedback admin-feedback-error" role="alert">{{ error }}</p>
      </form>
      <!-- 按钮关联原表单，保留原生必填校验，同时不被长提示词推到滚动末尾。 -->
      <template #footer>
        <button class="admin-button" type="button" :disabled="busy" @click="selected = null">
          取消</button
        ><button
          class="admin-button admin-button-primary"
          type="submit"
          :form="editFormId"
          :disabled="busy"
        >
          {{ busy ? '保存中…' : '保存条目' }}
        </button>
      </template>
    </LibraryDialog>
  </section>
</template>
<style scoped>
.admin-library {
  display: grid;
  gap: 20px;
}
.library-import-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: white;
  flex-wrap: wrap;
}
.library-import-bar > div:first-child {
  flex: 1;
  min-width: 200px;
}
.library-import-bar h2 {
  font-size: 14px;
}
.library-import-bar p {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.8;
  margin-top: 6px;
}
.admin-library-list {
  display: grid;
  gap: 12px;
}
.admin-library-list article {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: white;
}
.admin-library-list article > img {
  width: 96px;
  height: 76px;
  object-fit: cover;
  border-radius: 9px;
  flex: none;
}
.admin-library-list article > div {
  flex: 1;
  min-width: 0;
}
.admin-library-list h3 {
  font-size: 14px;
  overflow-wrap: anywhere;
}
.admin-library-list p,
.admin-library-list small {
  display: block;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.7;
  margin: 5px 0;
}
.admin-library-list footer {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.library-edit-form {
  display: grid;
  gap: 18px;
  padding: 24px;
}
.library-edit-form label {
  display: grid;
  gap: 8px;
  font-size: 12px;
  color: var(--muted);
}
.library-edit-form input,
.library-edit-form textarea {
  width: 100%;
  min-width: 0;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 9px;
  color: var(--ink);
  background: var(--panel);
  font: inherit;
}
.library-edit-form fieldset {
  display: grid;
  gap: 14px;
  border: 1px solid var(--line);
  padding: 15px;
  border-radius: 12px;
  min-width: 0;
}
.library-edit-form legend {
  font-size: 12px;
  color: var(--muted);
}
.library-field-editor {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 9px;
}
@media (max-width: 620px) {
  .admin-library-list article {
    flex-wrap: wrap;
  }
  .admin-library-list footer {
    flex-basis: 100%;
    justify-content: flex-end;
  }
  .admin-library-list article > img {
    width: 70px;
    height: 70px;
  }
  .library-field-editor {
    grid-template-columns: 1fr;
  }
  .library-edit-form input,
  .library-edit-form textarea {
    font-size: 16px;
  }
}
</style>
