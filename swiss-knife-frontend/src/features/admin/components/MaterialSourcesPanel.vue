<script setup lang="ts">
/** 来源管理复用现有对话框、选择控件与删除确认，不引入另一套浮层。 */
import { useId } from 'vue'
import { IconPlus, IconRefresh, IconPencil, IconTrash, IconExternalLink } from '@tabler/icons-vue'
import { useMaterialSources } from '../library/useMaterialSources'
import LibraryDialog from '../../library/components/LibraryDialog.vue'
import DeleteConfirmation from '../../library/components/DeleteConfirmation.vue'
import StudioSelect from '../../../components/StudioSelect.vue'
import StudioCheck from '../../../components/StudioCheck.vue'
import { formatDate } from '../../../api'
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
function confirmRemove(item: MaterialSource) {
  error.value = ''
  removing.value = item
}
</script>
<template>
  <section class="material-sources">
    <header class="admin-section-toolbar">
      <strong>{{ sources.length }} 个订阅来源</strong>
      <div class="material-row-actions">
        <button class="admin-button" type="button" :disabled="loading || busy" @click="load">
          <IconRefresh />刷新状态
        </button>
        <button
          class="admin-button admin-button-primary"
          type="button"
          :disabled="busy"
          @click="edit()"
        >
          <IconPlus />添加来源
        </button>
      </div>
    </header>
    <p
      v-if="error && !editor && !removing"
      class="admin-feedback admin-feedback-error"
      role="alert"
    >
      {{ error }}
    </p>
    <div v-if="loading && !sources.length" class="admin-loading" role="status">正在读取来源…</div>
    <div v-else-if="!sources.length" class="admin-panel admin-empty">还没有订阅来源。</div>
    <article v-for="item in sources" :key="item.id" class="admin-panel material-source-card">
      <div class="material-source-heading">
        <div>
          <h2>{{ item.name }}<span v-if="item.built_in" class="admin-badge">内置</span></h2>
          <a v-if="item.homepage" :href="item.homepage" target="_blank" rel="noopener noreferrer"
            >查看来源<IconExternalLink
          /></a>
        </div>
        <span class="admin-badge" :data-state="item.enabled ? 'succeeded' : 'failed'">{{
          item.enabled ? '已启用' : '已关闭'
        }}</span>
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
          <dd>{{ item.last_synced_at ? formatDate(item.last_synced_at) : '尚未同步' }}</dd>
        </div>
      </dl>
      <p v-if="item.last_error" class="admin-feedback admin-feedback-error" role="status">
        {{ item.last_error }}
      </p>
      <footer class="material-row-actions">
        <button
          class="admin-button"
          type="button"
          :disabled="busy || item.syncing || syncing.has(item.id) || !item.enabled"
          @click="sync(item)"
        >
          <IconRefresh :class="{ 'admin-spin': item.syncing || syncing.has(item.id) }" />{{
            item.syncing || syncing.has(item.id) ? '同步中…' : '立即同步'
          }}
        </button>
        <button
          class="admin-button"
          type="button"
          :disabled="busy || item.syncing || syncing.has(item.id)"
          @click="edit(item)"
        >
          <IconPencil />编辑
        </button>
        <button
          class="admin-button"
          type="button"
          :disabled="busy || item.syncing || syncing.has(item.id)"
          @click="toggle(item)"
        >
          {{ item.enabled ? '关闭来源' : '启用来源' }}
        </button>
        <button
          v-if="!item.built_in"
          class="admin-button material-danger"
          type="button"
          :disabled="busy || item.syncing || syncing.has(item.id)"
          @click="confirmRemove(item)"
        >
          <IconTrash />删除
        </button>
      </footer>
    </article>
    <LibraryDialog
      v-if="editor"
      :title="editor.id ? '编辑素材来源' : '添加素材来源'"
      :busy="busy"
      @close="editor = null"
    >
      <form :id="formId" class="material-source-form" @submit.prevent="save">
        <label
          >来源名称<input v-model="editor.draft.name" maxlength="120" required autofocus
        /></label>
        <label
          >JSON 订阅地址<input
            v-model="editor.draft.url"
            type="url"
            pattern="https://.*"
            maxlength="2000"
            placeholder="https://example.com/prompts.json"
            required
        /></label>
        <label
          >来源主页<input
            v-model="editor.draft.homepage"
            type="url"
            pattern="https://.*"
            maxlength="2000"
            placeholder="https://example.com"
        /></label>
        <label :for="`${formId}-interval`">同步周期</label>
        <StudioSelect
          :id="`${formId}-interval`"
          v-model="editor.draft.sync_interval_hours"
          label="同步周期"
          :options="[
            { value: 0, label: '仅手动' },
            { value: 1, label: '每小时' },
            { value: 6, label: '每 6 小时' },
            { value: 24, label: '每天' },
            { value: 168, label: '每周' },
          ]"
        />
        <StudioCheck v-model="editor.draft.enabled" :disabled="busy">启用来源</StudioCheck>
        <p v-if="error" class="admin-feedback admin-feedback-error" role="alert">{{ error }}</p>
      </form>
      <template #footer
        ><button class="admin-button" :disabled="busy" type="button" @click="editor = null">
          取消</button
        ><button
          class="admin-button admin-button-primary"
          :disabled="busy"
          :form="formId"
          type="submit"
        >
          {{ busy ? '保存中…' : '保存来源' }}
        </button></template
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
.material-sources {
  display: grid;
  gap: 16px;
}
.material-source-card {
  padding: 22px;
  display: grid;
  gap: 20px;
}
.material-source-heading {
  display: flex;
  justify-content: space-between;
  align-items: start;
  gap: 12px;
}
.material-source-heading h2 {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 16px;
}
.material-source-heading a {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--muted);
  font-size: 12px;
  margin-top: 8px;
}
.material-source-heading a svg {
  width: 14px;
  height: 14px;
}
.material-source-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}
.material-source-stats dt {
  color: var(--muted);
  font-size: 12px;
  margin-bottom: 6px;
}
.material-source-stats dd {
  margin: 0;
  font-size: 14px;
}
.material-row-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.material-danger {
  color: #bb3c53;
  margin-left: auto;
}
.material-source-form {
  padding: 24px;
  display: grid;
  gap: 20px;
}
.material-source-form label {
  display: grid;
  gap: 8px;
  font-size: 13px;
}
.material-source-form input {
  width: 100%;
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
  padding: 12px;
  color: var(--ink);
  font: inherit;
}
@media (max-width: 640px) {
  .material-source-stats {
    grid-template-columns: 1fr;
  }
  .material-source-form input {
    font-size: 16px;
  }
  .material-source-card {
    padding: 16px;
  }
}
</style>
