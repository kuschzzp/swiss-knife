<script setup lang="ts">
/**
 * 素材图片加载失败时的品牌占位图形：墨黑相框与山形、湖绿太阳点缀。
 * 只负责图形，具体文案由调用方保留；颜色固定为品牌墨黑/湖绿，不随主题切换。
 */
</script>

<template>
  <svg
    class="library-cover-placeholder"
    viewBox="0 0 160 120"
    fill="none"
    aria-hidden="true"
    focusable="false"
  >
    <rect
      x="12"
      y="12"
      width="136"
      height="96"
      rx="10"
      stroke="#111719"
      stroke-opacity="0.85"
      stroke-width="3"
    />
    <path
      d="M28 92 L60 56 L78 74 L98 48 L132 92"
      stroke="#111719"
      stroke-opacity="0.85"
      stroke-width="3"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
    <circle cx="112" cy="36" r="7" fill="#275565" />
  </svg>
</template>

<style scoped>
.library-cover-placeholder {
  display: block;
  width: 56%;
  max-width: 140px;
  height: auto;
}
</style>
