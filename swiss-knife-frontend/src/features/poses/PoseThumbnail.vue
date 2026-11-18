<script setup lang="ts">
/** 小图只保留最终像素；组件本身不创建持久WebGL画布。 */
import { ref, watch } from 'vue'
import { poseThumbnail } from './thumbnails'
import type { PoseState } from './types'
const props = defineProps<{ state?: PoseState; src?: string; name: string }>()
const url = ref('')
const failed = ref(false)
function imageFailed() {
  failed.value = true
  url.value = ''
}
watch(
  () => [props.state, props.src] as const,
  async ([state, src], _, onCleanup) => {
    let live = true
    onCleanup(() => {
      live = false
    })
    failed.value = false
    url.value = src || ''
    if (src || !state) return
    try {
      const result = await poseThumbnail(state)
      if (live) url.value = result
    } catch {
      if (live) failed.value = true
    }
  },
  { immediate: true },
)
</script>
<template>
  <div class="pose-thumbnail" :aria-busy="!url && !failed">
    <img
      v-if="url"
      :src="url"
      :alt="`${name}姿势预览`"
      width="240"
      height="280"
      @error="imageFailed"
    />
    <span v-else-if="failed">预览暂不可用</span>
    <span v-else class="spinner" aria-label="正在绘制姿势预览"></span>
  </div>
</template>
<style scoped>
.pose-thumbnail {
  display: grid;
  place-items: center;
  width: 100%;
  aspect-ratio: 6 / 7;
  overflow: hidden;
  background: #f1f4f8;
  color: var(--muted);
  font-size: 11px;
}
.pose-thumbnail img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.spinner {
  width: 20px;
  height: 20px;
}
</style>
