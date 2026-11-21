<script setup lang="ts">
/** 画面联想标题只负责轻量轮换，不修改提示词或触发生图。 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { IconPlayerPause, IconPlayerPlay } from '@tabler/icons-vue'

const props = defineProps<{ paused: boolean; editing: boolean }>()
const scenes = [
  '一场雨后的街景。',
  '一束落在窗边的光。',
  '一个尚未存在的世界。',
  '一座漂浮在云上的城。',
  '一片被晚霞染红的海。',
  '一间藏在森林里的小屋。',
]
const index = ref(0)
const manuallyPaused = ref(false)
const reducedMotion = ref(false)
const hidden = ref(false)
const caption = computed(() => (props.editing ? '这张图，还想改哪里？' : scenes[index.value]))
const canRotate = computed(
  () =>
    !props.paused &&
    !props.editing &&
    !manuallyPaused.value &&
    !reducedMotion.value &&
    !hidden.value,
)
let timer: ReturnType<typeof setInterval> | undefined
let motionPreference: MediaQueryList | undefined
let mounted = false

/** 输入、手动暂停、后台标签页均停止计时；恢复后重新给出完整的七秒阅读时间。 */
function syncRotation() {
  clearInterval(timer)
  timer = undefined
  if (mounted && canRotate.value) {
    timer = setInterval(() => {
      index.value = (index.value + 1) % scenes.length
    }, 7000)
  }
}
function syncMotionPreference() {
  reducedMotion.value = Boolean(motionPreference?.matches)
}
function syncVisibility() {
  hidden.value = document.hidden
}
watch(canRotate, syncRotation, { flush: 'sync' })
onMounted(() => {
  motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)')
  syncMotionPreference()
  syncVisibility()
  motionPreference.addEventListener('change', syncMotionPreference)
  document.addEventListener('visibilitychange', syncVisibility)
  mounted = true
  syncRotation()
})
onUnmounted(() => {
  mounted = false
  clearInterval(timer)
  motionPreference?.removeEventListener('change', syncMotionPreference)
  document.removeEventListener('visibilitychange', syncVisibility)
})
</script>

<template>
  <header class="creation-heading">
    <!-- 动态句子仅作视觉灵感，不通过 live region 每七秒打断读屏。 -->
    <h1 id="workspace-title" aria-label="图片创作">
      <Transition name="scene-caption" mode="out-in" :css="!reducedMotion">
        <span :key="caption" aria-hidden="true">{{ caption }}</span>
      </Transition>
    </h1>
    <button
      v-if="!reducedMotion && !editing"
      class="heading-motion-toggle"
      type="button"
      :aria-label="manuallyPaused ? '恢复灵感标题轮换' : '暂停灵感标题轮换'"
      :title="manuallyPaused ? '恢复轮换，输入时自动暂停' : '暂停标题轮换'"
      :aria-pressed="manuallyPaused"
      @click="manuallyPaused = !manuallyPaused"
    >
      <IconPlayerPlay v-if="manuallyPaused" aria-hidden="true" />
      <IconPlayerPause v-else aria-hidden="true" />
    </button>
  </header>
</template>

<style scoped>
/* 固定标题占位，文案切换不推动输入框；窄屏预留两行并避开暂停按钮。 */
.creation-heading {
  position: relative;
  max-width: 760px;
  margin: 0 auto 28px;
  text-align: center;
}
.creation-heading h1 {
  display: grid;
  place-items: center;
  height: 1.5em;
  margin: 0;
  padding-inline: 36px;
  color: var(--ink);
  font-size: clamp(28px, 3vw, 40px);
  font-weight: 600;
  line-height: 1.4;
  letter-spacing: -0.035em;
  text-wrap: balance;
}
.heading-motion-toggle {
  position: absolute;
  top: 50%;
  right: 0;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: var(--button-small-radius);
  background: transparent;
  color: var(--muted);
  transform: translateY(-50%);
}
.heading-motion-toggle:hover,
.heading-motion-toggle[aria-pressed='true'] {
  color: var(--accent);
  background: var(--accent-tint);
}
.heading-motion-toggle svg {
  width: 16px;
  height: 16px;
}
.scene-caption-enter-active,
.scene-caption-leave-active {
  transition:
    opacity 260ms ease,
    transform 260ms var(--motion-ease);
}
.scene-caption-enter-from {
  opacity: 0;
  transform: translateY(8px);
}
.scene-caption-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}
@media (max-width: 600px) {
  .creation-heading {
    margin-bottom: 18px;
  }
  .creation-heading h1 {
    height: 2.8em;
    padding-inline: 34px;
    font-size: clamp(22px, 6vw, 28px);
  }
}
@media (prefers-reduced-motion: reduce) {
  .scene-caption-enter-active,
  .scene-caption-leave-active {
    transition: none;
  }
}
</style>
