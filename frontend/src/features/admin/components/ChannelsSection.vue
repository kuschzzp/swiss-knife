<script setup lang="ts">
import { computed } from 'vue';
import { IconServer2, IconPlus, IconArrowRight } from '@tabler/icons-vue';
import type { AdminChannel, AdminModel } from '../types';
const props = defineProps<{ channels: AdminChannel[]; models: AdminModel[]; saveBusy: boolean }>();
const emit = defineEmits<{ edit: [item: AdminChannel | null, removing?: boolean]; catalog: [channel: AdminChannel]; toggle: [channel: AdminChannel] }>();
const collator = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' });
const orderedChannels = computed(() => [...props.channels].sort((a, b) => b.priority - a.priority || collator.compare(a.name, b.name) || a.id - b.id));
const channelModels = (id: number) => props.models.filter(row => row.channel_id === id);
</script>
<template>
            <div class="admin-section-toolbar">
              <span class="admin-context-label"
                >{{ channels.length }} 个渠道 ·
                {{
                  models.filter((row) => row.enabled).length
                }}
                个启用配置</span
              >
              <p>数字越大越优先，同级按渠道名称自然排序。</p>
            </div>
            <div v-if="!channels.length" class="admin-panel admin-empty">
              <span class="admin-symbol"><IconServer2 /></span>
              <h2>连接第一个生图渠道</h2>
              <button
                class="admin-button admin-button-primary"
                type="button"
                @click="emit('edit', null)"
              >
                <IconPlus /> 新增渠道
              </button>
            </div>
            <div v-else class="admin-channel-grid">
              <article
                v-for="(item, index) in orderedChannels"
                :key="item.id"
                class="admin-channel-card"
                :style="{ '--card-index': index }"
              >
                <header>
                  <div class="admin-channel-heading">
                    <span class="admin-channel-emblem"><IconServer2 /></span>
                    <h2>{{ item.name }}</h2>
                  </div>
                  <span
                    class="admin-badge"
                    :data-state="item.enabled ? 'succeeded' : 'neutral'"
                    >{{ item.enabled ? "已启用" : "已停用" }}</span
                  >
                </header>
                <p class="admin-channel-url">{{ item.base_url }}</p>
                <div class="admin-channel-facts">
                  <span
                    >优先级 <strong>{{ item.priority }}</strong></span
                  ><span
                    >已启用
                    <strong>{{
                      channelModels(item.id).filter((row) => row.enabled).length
                    }}</strong>
                    / {{ channelModels(item.id).length }} 模型</span
                  ><span>{{
                    item.has_api_key ? "密钥已加密" : "密钥未配置"
                  }}</span>
                </div>
                <div class="admin-channel-models">
                  <span
                    v-for="model in channelModels(item.id)
                      .filter((row) => row.enabled)
                      .slice(0, 4)"
                    :key="model.id"
                    class="admin-model-chip"
                    >{{ model.name }}<i v-if="model.is_default">默认</i></span
                  ><span
                    v-if="!channelModels(item.id).some((row) => row.enabled)"
                    class="admin-form-hint"
                    >拉取模型目录后勾选启用</span
                  ><span
                    v-if="
                      channelModels(item.id).filter((row) => row.enabled)
                        .length > 4
                    "
                    class="admin-model-chip"
                    >+{{
                      channelModels(item.id).filter((row) => row.enabled)
                        .length - 4
                    }}</span
                  >
                </div>
                <footer>
                  <button
                    class="admin-button admin-button-primary"
                    type="button"
                    :disabled="!item.has_api_key"
                    @click="emit('catalog', item)"
                  >
                    拉取与管理模型 <IconArrowRight /></button
                  ><button
                    class="admin-button"
                    type="button"
                    @click="emit('edit', item)"
                  >
                    配置</button
                  ><button
                    class="admin-channel-toggle"
                    type="button"
                    :disabled="saveBusy"
                    @click="emit('toggle', item)"
                  >
                    {{ item.enabled ? "停用" : "启用" }}</button
                  ><button
                    v-if="!channelModels(item.id).length"
                    class="admin-channel-toggle admin-danger-link"
                    type="button"
                    @click="
                      emit('edit', item, true)
                    "
                  >
                    删除
                  </button>
                </footer>
              </article>
            </div>
          </template>
