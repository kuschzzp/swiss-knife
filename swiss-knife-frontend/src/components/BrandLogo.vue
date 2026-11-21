<script setup lang="ts">
/**
 * 依墨统一品牌锁定组合：实际标志来自已确认的墨滴留白资产。
 * 图片中的 Y 为透明留白，反色时仍能透出登录页摄影背景。
 */
withDefaults(defineProps<{ inverse?: boolean; compact?: boolean; caption?: string }>(), {
  inverse: false,
  compact: false,
  caption: '',
})
</script>

<template>
  <span
    class="brand-logo"
    :class="{ 'brand-logo-inverse': inverse, 'brand-logo-compact': compact }"
  >
    <img class="brand-logo-symbol" src="/brand/yimo-mark.webp" alt="" width="36" height="36" />
    <span v-if="!compact" class="brand-logo-name">依墨</span>
    <span v-if="caption && !compact" class="brand-logo-caption">{{ caption }}</span>
  </span>
</template>

<style scoped>
.brand-logo {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  color: var(--ink, #111719);
  white-space: nowrap;
}
.brand-logo-symbol {
  display: block;
  width: 36px;
  height: 36px;
  flex: none;
  object-fit: contain;
}
.brand-logo-name {
  font-size: 23px;
  font-weight: 680;
  letter-spacing: 0.01em;
  line-height: 1.25;
}
.brand-logo-caption {
  margin-left: 7px;
  padding-left: 16px;
  border-left: 1px solid currentColor;
  color: inherit;
  font-size: 12px;
  font-weight: 450;
  opacity: 0.72;
}
.brand-logo-inverse {
  color: #fff;
}
.brand-logo-inverse .brand-logo-symbol {
  filter: brightness(0) invert(1);
}
@media (max-width: 440px) {
  .brand-logo-caption {
    display: none;
  }
}
</style>
