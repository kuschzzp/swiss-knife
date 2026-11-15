<script setup lang="ts">
import { computed, ref } from 'vue';
import { IconSearch, IconBooks, IconPlus, IconPhoto, IconArrowRight } from '@tabler/icons-vue';
import type { AdminTemplate } from '../types';
const props = defineProps<{ templates: AdminTemplate[] }>();
const emit = defineEmits<{ edit: [item: AdminTemplate | null, removing?: boolean] }>();
const templateQuery = ref('');
const shownTemplates = computed(() => props.templates.filter(row => `${row.name} ${row.category} ${row.prompt}`.toLocaleLowerCase().includes(templateQuery.value.trim().toLocaleLowerCase())));
</script>
<template>
            <div class="admin-section-toolbar">
              <label class="admin-search"
                ><IconSearch /><input
                  v-model="templateQuery"
                  aria-label="搜索模板"
                  placeholder="搜索名称、分类或提示词" /></label
              ><span class="admin-context-label"
                >{{ shownTemplates.length }} 个模板</span
              >
            </div>
            <div v-if="!templates.length" class="admin-panel admin-empty">
              <span class="admin-symbol"><IconBooks /></span>
              <h2>创建第一个提示词模板</h2>
              <button
                class="admin-button admin-button-primary"
                type="button"
                @click="emit('edit', null)"
              >
                <IconPlus /> 新增模板
              </button>
            </div>
            <div v-else class="admin-template-gallery">
              <article
                v-for="(item, index) in shownTemplates"
                :key="item.id"
                class="admin-template-card"
                :style="{ '--card-index': index }"
              >
                <button
                  class="admin-template-cover"
                  type="button"
                  :aria-label="`编辑模板 ${item.name}`"
                  @click="emit('edit', item)"
                >
                  <img
                    v-if="item.example_image_url"
                    :src="item.example_image_url"
                    :alt="item.name + '示例图'"
                  /><span v-else class="admin-no-cover"
                    ><IconPhoto /><span>未上传示例图</span
                    ><small>点击编辑并上传</small></span
                  ><span class="admin-cover-category">{{ item.category }}</span>
                </button>
                <div class="admin-template-card-content">
                  <div class="admin-template-title">
                    <h2>{{ item.name }}</h2>
                    <span
                      class="admin-badge"
                      :data-state="item.enabled ? 'succeeded' : 'neutral'"
                      >{{ item.enabled ? "启用" : "停用" }}</span
                    >
                  </div>
                  <p class="admin-template-excerpt">{{ item.prompt }}</p>
                  <div class="admin-template-tags">
                    <span>{{
                      item.requires_reference ? "需要参考图" : "文字生成"
                    }}</span
                    ><span>排序 {{ item.order }}</span>
                  </div>
                  <footer>
                    <button
                      class="admin-button"
                      type="button"
                      @click="emit('edit', item)"
                    >
                      编辑模板 <IconArrowRight /></button
                    ><button
                      class="admin-channel-toggle admin-danger-link"
                      type="button"
                      :aria-label="`删除模板 ${item.name}`"
                      @click="
                        emit('edit', item, true)
                      "
                    >
                      删除
                    </button>
                  </footer>
                </div>
              </article>
            </div>
            <div
              v-if="templates.length && !shownTemplates.length"
              class="admin-panel admin-empty"
            >
              没有匹配的模板。
            </div>
          </template>
