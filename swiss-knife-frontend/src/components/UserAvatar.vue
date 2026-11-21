<script setup lang="ts">
/** 统一圆形头像，当前文件不可用时回退到系统真实图片。 */
import { ref, watch } from 'vue'
const props = defineProps<{ src?: string | null; size?: number }>()
const failed = ref(false)
watch(
  () => props.src,
  () => {
    failed.value = false
  },
)
</script>
<template>
  <img
    class="user-avatar"
    :src="!failed && src ? src : '/brand/default-avatar.webp'"
    alt="用户头像"
    :width="size || 36"
    :height="size || 36"
    :style="{ width: `${size || 36}px`, height: `${size || 36}px` }"
    @error="failed = true"
  />
</template>
<style scoped>
.user-avatar {
  display: block;
  flex: none;
  border-radius: 50%;
  object-fit: cover;
  background: var(--accent-tint);
  border: 1px solid var(--line);
}
</style>
