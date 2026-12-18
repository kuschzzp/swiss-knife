<script setup lang="ts">
/** 渠道卡片只管理展示筛选；增删、启停仍由管理台原有流程处理。 */
import { computed, ref } from 'vue'
import {
  IconServer2,
  IconPlus,
  IconChevronDown,
  IconKey,
  IconSearch,
  IconStar,
} from '@tabler/icons-vue'
import type { AdminChannel, AdminModel } from '../types'
const props = defineProps<{ channels: AdminChannel[]; models: AdminModel[]; saveBusy: boolean }>()
const emit = defineEmits<{
  edit: [item: AdminChannel | null, removing?: boolean]
  toggle: [channel: AdminChannel]
}>()
const query = ref('')
const status = ref('all')
const modelPopoverOpen = ref<Record<number, boolean>>({})
const collator = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })
const channelModels = (id: number) => props.models.filter((row) => row.channel_id === id)
const enabledModels = (id: number) =>
  channelModels(id)
    .filter((row) => row.enabled)
    .sort((a, b) => Number(b.is_default) - Number(a.is_default) || collator.compare(a.name, b.name))
const filters = computed(() => [
  { label: `全部 ${props.channels.length}`, value: 'all' },
  { label: `已启用 ${props.channels.filter((row) => row.enabled).length}`, value: 'enabled' },
  { label: `已停用 ${props.channels.filter((row) => !row.enabled).length}`, value: 'disabled' },
])
const orderedChannels = computed(() => {
  const search = query.value.trim().toLocaleLowerCase()
  return props.channels
    .filter(
      (row) =>
        (status.value === 'all' || row.enabled === (status.value === 'enabled')) &&
        (!search ||
          `${row.name} ${row.base_url} ${row.protocol} ${channelModels(row.id)
            .map((model) => `${model.name} ${model.upstream_model}`)
            .join(' ')}`
            .toLocaleLowerCase()
            .includes(search)),
    )
    .sort((a, b) => b.priority - a.priority || collator.compare(a.name, b.name) || a.id - b.id)
})
function clearFilters() {
  query.value = ''
  status.value = 'all'
}
</script>
<template>
  <div class="channel-list-toolbar">
    <ElSegmented v-model="status" :options="filters" aria-label="按渠道状态筛选" />
    <ElInput
      v-model="query"
      class="channel-list-search"
      placeholder="搜索渠道、地址或模型"
      aria-label="搜索渠道、地址或模型"
      clearable
      :prefix-icon="IconSearch"
    />
  </div>
  <div v-if="!channels.length" class="admin-panel">
    <ElEmpty description="连接第一个生图渠道，选择可供创作台使用的模型。">
      <ElButton type="primary" @click="emit('edit', null)"><IconPlus />新增渠道</ElButton>
    </ElEmpty>
  </div>
  <ElEmpty v-else-if="!orderedChannels.length" description="没有匹配的渠道，试试其他名称或状态。">
    <ElButton @click="clearFilters">清除筛选</ElButton>
  </ElEmpty>
  <div v-else class="channel-cards" aria-label="渠道列表">
    <article
      v-for="item in orderedChannels"
      :key="item.id"
      class="channel-card"
      :class="{ 'is-disabled': !item.enabled }"
    >
      <header class="channel-card-header">
        <span class="channel-card-emblem" :data-protocol="item.protocol"><IconServer2 /></span>
        <div class="channel-card-identity">
          <h2 :title="item.name">{{ item.name }}</h2>
          <span class="channel-card-protocol">{{
            item.protocol === 'gemini' ? 'GOOGLE GEMINI' : 'OPENAI COMPATIBLE'
          }}</span>
        </div>
        <ElTag :type="item.enabled ? 'success' : 'info'" effect="light" size="small" round>{{
          item.enabled ? '已启用' : '已停用'
        }}</ElTag>
      </header>
      <div class="channel-card-connection">
        <code :title="item.base_url" :aria-label="`API 地址：${item.base_url}`">{{
          item.base_url
        }}</code>
        <div class="channel-card-meta">
          <span class="channel-card-key" :class="{ 'is-missing': !item.has_api_key }"
            ><IconKey />{{ item.has_api_key ? '密钥已保存' : '尚未配置密钥' }}</span
          >
          <span>优先级 {{ item.priority }}</span>
        </div>
      </div>
      <div class="channel-card-models">
        <span class="channel-card-caption"
          >模型
          <span
            >{{ enabledModels(item.id).length }} / {{ channelModels(item.id).length }} 已启用</span
          ></span
        >
        <ElPopover
          v-if="enabledModels(item.id).length"
          v-model:visible="modelPopoverOpen[item.id]"
          :trigger="['hover', 'click']"
          placement="top-start"
          :width="340"
          :popper-style="{ maxWidth: 'calc(100vw - 32px)' }"
          :show-after="100"
          :hide-after="120"
        >
          <template #reference>
            <ElButton
              link
              class="studio-action channel-card-chips channel-card-model-trigger"
              :aria-label="`查看${item.name}的全部 ${enabledModels(item.id).length} 个已启用模型`"
              :aria-expanded="!!modelPopoverOpen[item.id]"
              @keydown.esc.stop.prevent="modelPopoverOpen[item.id] = false"
            >
              <ElTag
                v-for="model in enabledModels(item.id).slice(0, 2)"
                :key="model.id"
                :type="model.is_default ? 'primary' : 'info'"
                effect="plain"
                :class="{ 'is-default': model.is_default }"
                ><IconStar v-if="model.is_default" /><span>{{ model.name }}</span
                ><small v-if="model.is_default">默认</small></ElTag
              >
              <span v-if="enabledModels(item.id).length > 2" class="channel-card-model-more"
                >+{{ enabledModels(item.id).length - 2 }}</span
              >
            </ElButton>
          </template>
          <p class="channel-model-popover-heading">{{ item.name }} · 已启用模型</p>
          <ul
            class="channel-model-popover-list"
            tabindex="0"
            aria-label="全部已启用模型"
            @keydown.esc.stop.prevent="modelPopoverOpen[item.id] = false"
          >
            <li v-for="model in enabledModels(item.id)" :key="model.id">
              <div>
                <span>{{ model.name }}</span>
                <code v-if="model.upstream_model !== model.name">{{ model.upstream_model }}</code>
              </div>
              <ElTag v-if="model.is_default" type="primary" effect="plain" size="small">默认</ElTag>
            </li>
          </ul>
        </ElPopover>
        <p v-else class="channel-card-empty">
          {{
            channelModels(item.id).length
              ? '模型均已停用，可进入配置调整。'
              : '还没有添加模型，完成配置后即可使用。'
          }}
        </p>
      </div>
      <footer class="channel-card-footer">
        <ElSwitch
          size="small"
          :model-value="item.enabled"
          :disabled="saveBusy"
          :aria-label="`${item.enabled ? '停用' : '启用'}渠道 ${item.name}`"
          @change="emit('toggle', item)"
        />
        <ElButton link class="list-action channel-card-configure" @click="emit('edit', item)"
          >配置渠道</ElButton
        >
        <ElDropdown trigger="click" :disabled="saveBusy" @command="emit('edit', item, true)">
          <ElButton
            link
            class="list-action"
            :disabled="saveBusy"
            :aria-label="`${item.name}的更多操作`"
            >更多<IconChevronDown aria-hidden="true"
          /></ElButton>
          <template #dropdown
            ><ElDropdownMenu
              ><ElDropdownItem command="delete" class="channel-delete-action"
                >删除渠道</ElDropdownItem
              ></ElDropdownMenu
            ></template
          >
        </ElDropdown>
      </footer>
    </article>
  </div>
</template>
<style scoped>
.channel-list-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}
.channel-list-search {
  width: 290px;
}
.channel-cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  align-items: start;
  gap: 16px;
}
.channel-card {
  box-sizing: border-box;
  height: 250px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--white);
  box-shadow: 0 3px 14px rgb(17 23 25 / 2%);
  overflow: hidden;
  transition:
    border-color 160ms,
    box-shadow 160ms;
}
.channel-card:hover {
  border-color: #c7d4d7;
  box-shadow: var(--surface-shadow);
}
.channel-card-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 16px 16px 12px;
  flex-shrink: 0;
}
.channel-card-emblem {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  flex: none;
  border: 1px solid #dfe8e9;
  border-radius: 9px;
  background: #f0f5f5;
  color: var(--accent);
}
.channel-card-emblem svg {
  width: 17px;
  height: 17px;
}
.channel-card-emblem[data-protocol='gemini'] {
  color: #62618c;
  background: #f3f2f8;
  border-color: #e8e6f0;
}
.channel-card-identity {
  flex: 1;
  min-width: 0;
}
.channel-card-protocol {
  display: block;
  margin-top: 3px;
  color: var(--muted);
  font-size: 10px;
  letter-spacing: 0.04em;
  line-height: 1.4;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.channel-card-identity h2 {
  font-size: 15px;
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.channel-card-connection {
  display: grid;
  gap: 8px;
  margin: 0 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--line);
  flex-shrink: 0;
}
.channel-card-meta {
  display: flex;
  align-items: center;
  gap: 5px 12px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.5;
}
.channel-card-meta > :last-child {
  margin-left: auto;
}
.channel-card-caption {
  display: flex;
  justify-content: space-between;
  gap: 4px 12px;
  color: var(--ink);
  font-size: 11px;
  font-weight: 550;
  white-space: nowrap;
}
.channel-card-caption > span {
  color: var(--muted);
  font-size: 11px;
  font-weight: 400;
}
.channel-card-connection code {
  display: block;
  color: #53636a;
  font-size: 12px;
  line-height: 1.5;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.channel-card-key {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--muted);
  font-size: 11px;
}
.channel-card-key svg {
  width: 12px;
  height: 12px;
}
.channel-card-key.is-missing {
  color: #a1723e;
}
.channel-card-models {
  padding: 12px 16px 14px;
  flex: 1;
  min-height: 0;
}
.channel-card-chips {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 6px;
  margin-top: 8px;
  height: 28px;
}
.channel-card-model-trigger {
  width: 100%;
  padding: 0;
  border: 0;
  border-radius: 6px;
  color: inherit;
  background: transparent;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.channel-card-model-trigger:focus-visible,
.channel-model-popover-list:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.channel-card-chips :deep(.el-tag) {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 100%;
  height: 24px;
  padding: 2px 7px;
  border-radius: 6px;
}
.channel-card-chips :deep(.el-tag__content) {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  overflow: hidden;
}
.channel-card-chips :deep(.el-tag__content > span) {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.channel-card-model-more {
  flex: none;
  padding-inline: 3px;
  color: var(--muted);
  font-size: 12px;
}
.channel-card-chips .is-default {
  color: var(--accent);
  border-color: #c8d9dd;
  background: #f2f7f7;
}
.channel-card-chips svg {
  flex: none;
  width: 12px;
  height: 12px;
}
.channel-card-chips small {
  flex: none;
  font-size: 9px;
}
.channel-card-empty {
  margin-top: 8px;
  color: var(--muted);
  font-size: 12px;
  line-height: 28px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.channel-model-popover-heading {
  margin: 0 0 8px;
  color: var(--ink);
  font-size: 12px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.channel-model-popover-list {
  max-height: min(280px, calc(100dvh - 100px));
  margin: 0;
  padding: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  list-style: none;
}
.channel-model-popover-list li {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 9px 0;
  line-height: 1.5;
}
.channel-model-popover-list li + li {
  border-top: 1px solid var(--line);
}
.channel-model-popover-list li > div {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.channel-model-popover-list code {
  display: block;
  margin-top: 3px;
  color: var(--muted);
  font-size: 11px;
}
.channel-model-popover-list :deep(.el-tag) {
  flex: none;
}
.channel-card-footer {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 8px 16px;
  border-top: 1px solid var(--line);
  flex-shrink: 0;
}
.channel-card-configure {
  margin-left: auto;
}
.channel-card-footer :deep(.el-switch) {
  --el-switch-on-color: var(--accent);
  min-height: 34px;
}
.channel-card-footer svg {
  width: 15px;
  height: 15px;
}
.channel-card.is-disabled .channel-card-emblem {
  filter: grayscale(0.6);
}
@media (max-width: 1280px) {
  .channel-cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 760px) {
  .channel-cards {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 600px) {
  .channel-list-search {
    width: 100%;
  }
}
</style>
<style>
.channel-delete-action {
  color: var(--danger);
}
</style>
