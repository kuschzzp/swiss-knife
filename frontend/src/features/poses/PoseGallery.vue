<script setup lang="ts">
/** 图库只展示预设和私人姿势；进入编辑器必须由明确的新增、编辑或复制动作触发。 */
import { computed, ref } from 'vue'
import { IconPlus, IconCopy, IconEdit, IconArrowRight } from '@tabler/icons-vue'
import PoseThumbnail from './PoseThumbnail.vue'
import { createPoseState, posePresets } from './poses'
import { editablePose } from './service'
import type { PersonalPose } from './service'
import type { PoseState } from './types'

defineProps<{
  personal: PersonalPose[]
  loading: boolean
  error: string
  loggedIn: boolean
  busy?: boolean
}>()
const emit = defineEmits<{
  create: []
  edit: [asset: PersonalPose]
  copy: [state: PoseState]
  use: [value: PoseState | PersonalPose]
  reload: []
  login: []
}>()
const section = defineModel<'presets' | 'personal'>('section', { default: 'presets' })
const category = ref('')
const presets = posePresets.map((preset) => ({ ...preset, state: createPoseState(preset.id) }))
const shown = computed(() =>
  presets.filter((preset) => !category.value || preset.category === category.value),
)
const categories = ['', '站姿', '坐跪', '手臂', '动态', '伸展']
</script>
<template>
  <div class="pose-gallery">
    <header class="pose-gallery-heading">
      <div>
        <h1>姿势图库</h1>
        <p>选一个动作开始，也可以创建自己的姿势。</p>
      </div>
      <button class="button primary" type="button" :disabled="busy" @click="emit('create')">
        <IconPlus />新增姿势
      </button>
    </header>
    <div class="pose-gallery-navigation">
      <div class="pose-gallery-tabs" role="group" aria-label="姿势图库范围">
        <button type="button" :aria-pressed="section === 'presets'" @click="section = 'presets'">
          预设姿势 <span>{{ presets.length }}</span>
        </button>
        <button type="button" :aria-pressed="section === 'personal'" @click="section = 'personal'">
          我的姿势 <span>{{ personal.length }}</span>
        </button>
      </div>
      <div
        v-if="section === 'presets'"
        class="pose-gallery-filters"
        role="group"
        aria-label="筛选姿势分类"
      >
        <button
          v-for="item in categories"
          :key="item"
          type="button"
          :aria-pressed="category === item"
          @click="category = item"
        >
          {{ item || '全部' }}
        </button>
      </div>
    </div>
    <div v-if="section === 'presets'" class="pose-gallery-grid">
      <article v-for="preset in shown" :key="preset.id" class="pose-gallery-card">
        <button
          class="pose-gallery-preview"
          type="button"
          :disabled="busy"
          :aria-label="`使用${preset.name}姿势`"
          @click="emit('use', preset.state)"
        >
          <PoseThumbnail :state="preset.state" :name="preset.name" />
        </button>
        <div class="pose-gallery-card-info">
          <h2>{{ preset.name }}</h2>
          <span>{{ preset.category }}</span>
        </div>
        <p class="pose-gallery-description">{{ preset.description }}</p>
        <div class="pose-gallery-card-actions">
          <button
            class="button secondary"
            type="button"
            :disabled="busy"
            @click="emit('copy', preset.state)"
          >
            <IconCopy />复制
          </button>
          <button
            class="button secondary"
            type="button"
            :disabled="busy"
            @click="emit('use', preset.state)"
          >
            使用姿势<IconArrowRight />
          </button>
        </div>
      </article>
    </div>
    <div v-else-if="!loggedIn" class="pose-gallery-empty">
      <h2>保存你的专属动作</h2>
      <p>登录后，创建和保存的姿势会出现在这里。</p>
      <button class="button primary" type="button" @click="emit('login')">登录账号</button>
    </div>
    <div v-else-if="loading" class="pose-gallery-empty" role="status">
      <span class="spinner"></span>
      <p>正在加载我的姿势…</p>
    </div>
    <div v-else-if="error" class="pose-gallery-empty" role="alert">
      <p>{{ error }}</p>
      <button class="button secondary" type="button" @click="emit('reload')">重新加载</button>
    </div>
    <div v-else-if="!personal.length" class="pose-gallery-empty">
      <h2>还没有自己的姿势</h2>
      <p>新增姿势，或复制一个预设调整后保存。</p>
      <button class="button primary" type="button" @click="emit('create')">
        <IconPlus />新增姿势
      </button>
    </div>
    <div v-else class="pose-gallery-grid">
      <article v-for="asset in personal" :key="asset.id + asset.url" class="pose-gallery-card">
        <button
          class="pose-gallery-preview"
          type="button"
          :disabled="busy"
          :aria-label="`使用${asset.name}姿势`"
          @click="emit('use', asset)"
        >
          <PoseThumbnail :src="asset.url" :name="asset.name" />
        </button>
        <div class="pose-gallery-card-info">
          <h2>{{ asset.name }}</h2>
          <span>我的姿势</span>
        </div>
        <p class="pose-gallery-description">
          {{ editablePose(asset) ? '已保存关节与构图，可继续编辑' : '已保存的姿势图片' }}
        </p>
        <div class="pose-gallery-card-actions">
          <button
            v-if="editablePose(asset)"
            class="button secondary"
            type="button"
            :disabled="busy"
            @click="emit('edit', asset)"
          >
            <IconEdit />编辑
          </button>
          <button
            v-if="editablePose(asset)"
            class="button secondary"
            type="button"
            :disabled="busy"
            @click="emit('copy', editablePose(asset)!)"
          >
            <IconCopy />复制
          </button>
          <button
            class="button secondary pose-card-use"
            type="button"
            :disabled="busy"
            @click="emit('use', asset)"
          >
            使用<IconArrowRight />
          </button>
        </div>
      </article>
    </div>
  </div>
</template>
<style scoped>
.pose-gallery {
  display: grid;
  gap: 22px;
}
.pose-gallery-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.pose-gallery-heading h1 {
  font-size: 23px;
  letter-spacing: -0.6px;
  font-weight: 650;
}
.pose-gallery-heading p {
  margin-top: 7px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--muted);
}
.pose-gallery-heading > .button {
  flex: none;
}
.pose-gallery-navigation {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  border-bottom: 1px solid var(--line);
  padding-bottom: 14px;
}
.pose-gallery-tabs,
.pose-gallery-filters {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.pose-gallery-tabs button,
.pose-gallery-filters button {
  border: 0;
  background: transparent;
  color: var(--muted);
  min-height: 36px;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 12px;
}
.pose-gallery-tabs button {
  font-weight: 600;
  font-size: 13px;
}
.pose-gallery-tabs span {
  margin-left: 5px;
  font-size: 10px;
  font-weight: 450;
}
.pose-gallery-tabs button[aria-pressed='true'],
.pose-gallery-filters button[aria-pressed='true'] {
  background: var(--blue-tint);
  color: var(--blue);
}
.pose-gallery-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
  gap: 18px;
}
.pose-gallery-card {
  min-width: 0;
  overflow: hidden;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 15px;
  background: white;
}
.pose-gallery-preview {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  border-radius: 9px;
  overflow: hidden;
  background: #f1f4f8;
}
.pose-gallery-preview :deep(.pose-thumbnail) {
  aspect-ratio: 6 / 7;
}
.pose-gallery-card-info {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 14px 5px 8px;
}
.pose-gallery-card-info h2 {
  font-size: 13px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.pose-gallery-card-info > span {
  flex: none;
  font-size: 9px;
  color: var(--muted);
}
.pose-gallery-description {
  min-height: 35px;
  margin: 0 5px 13px;
  font-size: 10px;
  line-height: 1.7;
  color: var(--muted);
}
.pose-gallery-card-actions {
  display: flex;
  gap: 6px;
}
.pose-gallery-card-actions .button {
  flex: 1;
  min-width: 0;
  min-height: 35px;
  gap: 5px;
  padding: 7px 5px;
  font-size: 10px;
}
.pose-gallery-card-actions svg {
  width: 13px;
  height: 13px;
}
.pose-gallery-empty {
  display: flex;
  min-height: 300px;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 16px;
  text-align: center;
  padding: 30px 15px;
}
.pose-gallery-empty h2 {
  font-size: 17px;
  font-weight: 550;
}
.pose-gallery-empty p {
  font-size: 12px;
  line-height: 1.8;
  color: var(--muted);
}
.pose-gallery button:focus-visible {
  outline: 2px solid var(--blue);
  outline-offset: 3px;
}
@media (max-width: 620px) {
  .pose-gallery {
    gap: 17px;
  }
  .pose-gallery-heading {
    align-items: flex-start;
  }
  .pose-gallery-heading h1 {
    font-size: 20px;
  }
  .pose-gallery-heading p {
    max-width: 180px;
    font-size: 11px;
  }
  .pose-gallery-heading .button {
    min-height: 40px;
    padding-inline: 10px;
    font-size: 11px;
  }
  .pose-gallery-navigation {
    gap: 10px;
  }
  .pose-gallery-filters {
    width: 100%;
    gap: 3px;
  }
  .pose-gallery-filters button {
    flex: 1;
    padding-inline: 5px;
    font-size: 11px;
  }
  .pose-gallery-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
  .pose-gallery-card {
    border-radius: 12px;
    padding: 6px;
  }
  .pose-gallery-card-info {
    flex-wrap: wrap;
    gap: 4px;
    margin-inline: 3px;
  }
  .pose-gallery-card-info h2 {
    font-size: 12px;
  }
  .pose-gallery-description {
    font-size: 9px;
    margin-inline: 3px;
  }
  .pose-gallery-card-actions {
    flex-wrap: wrap;
    gap: 4px;
  }
  .pose-gallery-card-actions .button {
    min-height: 38px;
    font-size: 9px;
  }
  .pose-card-use {
    flex-basis: 100% !important;
  }
}
</style>
