<script setup lang="ts">
import { toastError } from '../../../shared/toasts'

import { useErrorToast } from '../../../shared/useErrorToast'

/** 来源管理复用现有对话框、选择控件与删除确认，不引入另一套浮层。 */
import { ref, useId } from 'vue'
import { fieldRule, textError, urlError } from '../../../shared/form'
import type { StudioFormHandle } from '../../../shared/form'
import { IconPlus, IconRefresh, IconPencil, IconTrash, IconExternalLink } from '@tabler/icons-vue'
import { useMaterialSources } from '../library/useMaterialSources'
import LibraryDialog from '../../library/components/LibraryDialog.vue'
import DeleteConfirmation from '../../library/components/DeleteConfirmation.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import StudioToggle from '../../../components/StudioToggle.vue'
import type { MaterialSource } from '../library/types'
const props = defineProps<{ refreshToken: number }>()
const emit = defineEmits<{ failed: [cause: unknown] }>()
const {
  sources,
  loading,
  busy,
  error,
  editor,
  removing,
  syncing,
  load,
  edit,
  save,
  toggle,
  remove,
  sync,
} = useMaterialSources(
  () => props.refreshToken,
  (cause) => emit('failed', cause),
)
const formId = `source-${useId()}`
const form = ref<StudioFormHandle>()
const rules = {
  name: fieldRule((value) => textError(value, '来源名称', 120)),
  url: fieldRule((value) => urlError(value, '订阅地址', true)),
  homepage: fieldRule((value) => urlError(value, '来源主页', true, true)),
}
async function submit() {
  if (busy.value || !(await form.value?.validate())) return
  save()
}
function confirmRemove(item: MaterialSource) {
  error.value = ''
  removing.value = item
}

useErrorToast(error)
</script>
<template>
  <section class="material-sources">
    <header class="admin-section-toolbar">
      <strong>{{ sources.length }} 个订阅来源</strong>
      <div class="material-row-actions">
        <ElButton :disabled="loading || busy" @click="load"> <IconRefresh />刷新状态 </ElButton>
        <ElButton type="primary" :disabled="busy" @click="edit()"> <IconPlus />添加来源 </ElButton>
      </div>
    </header>

    <div v-if="loading && !sources.length" class="admin-loading" role="status">正在读取来源…</div>
    <ElEmpty v-else-if="!sources.length" description="还没有订阅来源，添加订阅地址以同步素材。" />
    <article v-for="item in sources" :key="item.id" class="admin-panel material-source-card">
      <div class="material-source-heading">
        <div>
          <h2>{{ item.name }}<span v-if="item.built_in" class="admin-badge">内置</span></h2>
          <a v-if="item.homepage" :href="item.homepage" target="_blank" rel="noopener noreferrer"
            >查看来源<IconExternalLink
          /></a>
        </div>
        <ElTag :type="item.enabled ? 'success' : 'info'">{{
          item.enabled ? '已启用' : '已关闭'
        }}</ElTag>
        <ElButton
          link
          v-if="item.last_error"
          class="studio-action text-button"
          @click="toastError(item.last_error)"
        >
          查看失败原因
        </ElButton>
      </div>
      <dl class="material-source-stats">
        <div>
          <dt>素材数量</dt>
          <dd>{{ item.item_count }}</dd>
        </div>
        <div>
          <dt>同步周期</dt>
          <dd>
            {{ item.sync_interval_hours ? `每 ${item.sync_interval_hours} 小时` : '仅手动同步' }}
          </dd>
        </div>
        <div>
          <dt>最近成功</dt>
          <dd><StudioTime :value="item.last_synced_at" placeholder="尚未同步" /></dd>
        </div>
      </dl>
      <footer class="material-row-actions">
        <ElButton
          size="small"
          :disabled="busy || item.syncing || syncing.has(item.id) || !item.enabled"
          @click="sync(item)"
        >
          <IconRefresh :class="{ 'admin-spin': item.syncing || syncing.has(item.id) }" />{{
            item.syncing || syncing.has(item.id) ? '同步中…' : '立即同步'
          }}
        </ElButton>
        <ElButton
          size="small"
          :disabled="busy || item.syncing || syncing.has(item.id)"
          @click="edit(item)"
        >
          <IconPencil />编辑
        </ElButton>
        <ElButton
          size="small"
          :disabled="busy || item.syncing || syncing.has(item.id)"
          @click="toggle(item)"
        >
          {{ item.enabled ? '关闭来源' : '启用来源' }}
        </ElButton>
        <ElButton
          size="small"
          type="danger"
          text
          v-if="!item.built_in"
          :disabled="busy || item.syncing || syncing.has(item.id)"
          @click="confirmRemove(item)"
        >
          <IconTrash />删除
        </ElButton>
      </footer>
    </article>
    <LibraryDialog
      v-if="editor"
      :title="editor.id ? '编辑素材来源' : '添加素材来源'"
      :busy="busy"
      @close="editor = null"
    >
      <StudioForm
        ref="form"
        :model="editor.draft"
        :rules="rules"
        :disabled="busy"
        v-if="editor"
        novalidate
        :id="formId"
        class="material-source-form"
        @submit="submit"
      >
        <ElFormItem label="来源名称" prop="name"
          ><ElInput v-model="editor.draft.name" maxlength="120" autofocus
        /></ElFormItem>
        <ElFormItem label="JSON 订阅地址" prop="url"
          ><ElInput
            v-model="editor!.draft.url"
            type="url"
            pattern="https://.*"
            maxlength="2000"
            placeholder="https://example.com/prompts.json"
            required
        /></ElFormItem>
        <ElFormItem label="来源主页" prop="homepage"
          ><ElInput
            v-model="editor!.draft.homepage"
            type="url"
            pattern="https://.*"
            maxlength="2000"
            placeholder="https://example.com"
        /></ElFormItem>
        <ElFormItem label="同步周期" prop="sync_interval_hours">
          <StudioSelect
            :id="`${formId}-interval`"
            v-model="editor!.draft.sync_interval_hours"
            label="同步周期"
            :options="[
              { value: 0, label: '仅手动' },
              { value: 1, label: '每小时' },
              { value: 6, label: '每 6 小时' },
              { value: 24, label: '每天' },
              { value: 168, label: '每周' },
            ]"
          />
        </ElFormItem>
        <StudioToggle v-model="editor!.draft.enabled" :disabled="busy">启用来源</StudioToggle>
      </StudioForm>
      <template #footer
        ><ElButton :disabled="busy" @click="editor = null"> 取消</ElButton>
        <ElButton type="primary" :loading="busy" :form="formId" native-type="submit">
          {{ busy ? '保存中…' : '保存来源' }}
        </ElButton></template
      >
    </LibraryDialog>
    <DeleteConfirmation
      v-if="removing"
      :name="removing.name"
      description="将删除此来源及其订阅素材。个人配方和生成记录保留。此操作无法撤销。"
      :busy="busy"
      :error="error"
      @close="removing = null"
      @confirm="remove"
    />
  </section>
</template>
<style scoped>
/* 来源卡片保留同步状态和失败恢复动作；不把可变名称或日期限制在固定高度内。 */
.material-sources {
  display: grid;
  gap: 8px;
}
.material-sources > .admin-section-toolbar {
  margin-bottom: 0;
}
.material-sources > .admin-section-toolbar > strong {
  color: var(--admin-muted);
  font-size: 13px;
  font-weight: 400;
}
.material-source-card {
  display: grid;
  grid-template-columns: minmax(180px, 1fr) minmax(250px, 1.3fr) auto;
  align-items: center;
  gap: 16px;
  padding: 14px 16px;
  border-radius: 9px;
}
.material-source-heading {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: 14px;
}
.material-source-heading > div {
  min-width: 0;
}
.material-source-heading h2 {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 12px;
  overflow-wrap: anywhere;
}
.material-source-heading a {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-top: 3px;
  color: var(--admin-muted);
  font-size: 12px;
}
.material-source-heading a:hover {
  color: var(--admin-accent);
}
.material-source-heading a svg {
  width: 14px;
  height: 14px;
}
.material-source-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 0;
}
.material-source-stats dt {
  margin-bottom: 3px;
  color: var(--admin-muted);
  font-size: 12px;
}
.material-source-stats dd {
  margin: 0;
  font-size: 14px;
  overflow-wrap: anywhere;
}
.material-row-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.material-source-card footer {
  justify-content: flex-end;
  gap: 5px;
}
.material-danger {
  color: var(--admin-danger);
}
.material-source-form {
  display: grid;
  gap: 20px;
  padding: 24px;
}
.material-source-form label {
  display: grid;
  gap: 8px;
  font-size: 14px;
  font-weight: 500;
}
.material-source-form input:not(.el-input__inner) {
  width: 100%;
  min-width: 0;
  padding: 11px 12px;
  border: 1px solid var(--admin-line, #e2e6e8);
  border-radius: 8px;
  color: var(--admin-ink, #111719);
  background: #fff;
  font: inherit;
}
.material-source-card footer .admin-button {
  min-height: 32px;
  padding: 5px 8px;
  font-size: 12px;
}
.material-source-heading {
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
}
.material-source-heading > .text-button {
  font-size: 12px;
}
@media (max-width: 1380px) {
  .material-source-card {
    grid-template-columns: minmax(180px, 1fr) minmax(250px, 1fr);
    gap: 10px 16px;
  }
  .material-source-card footer {
    grid-column: 1 / -1;
    justify-content: flex-start;
  }
}
@media (max-width: 640px) {
  .material-source-card {
    grid-template-columns: minmax(0, 1fr);
    padding: 12px;
  }

  .material-source-stats {
    grid-template-columns: minmax(0, 1fr);
    gap: 18px;
  }
  .material-source-stats > div {
    display: flex;
    align-items: start;
    justify-content: space-between;
    gap: 16px;
  }
  .material-source-stats dt {
    margin-bottom: 0;
    white-space: nowrap;
  }
  .material-source-stats dd {
    text-align: right;
  }
  .material-source-form {
    padding: 20px 16px;
  }
  .material-source-form input {
    font-size: 16px;
  }
  .material-source-card {
    padding: 12px;
  }
  .material-danger {
    margin-left: 0;
  }
}
</style>
