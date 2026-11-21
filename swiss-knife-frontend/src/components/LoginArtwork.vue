<script setup lang="ts">
/** 背景仅展示固定作品，品牌与文案独立于图片，避免图片内文字失真。 */
import BrandLogo from './BrandLogo.vue'
</script>

<template>
  <aside class="login-artwork" aria-labelledby="login-art-title">
    <img
      class="login-artwork-image"
      src="/brand/yimo-login.webp"
      alt="日照雪山映入湖面，红色列车沿着湖岸驶过"
      fetchpriority="high"
      decoding="async"
    />
    <div class="login-artwork-shade" aria-hidden="true"></div>
    <div class="login-artwork-brand"><BrandLogo inverse caption="AI 图像工作室" /></div>
    <div class="login-artwork-copy">
      <p class="login-artwork-eyebrow">YIMO STUDIO</p>
      <h2 id="login-art-title">灵感，<br />在这里成像。</h2>
      <p class="login-artwork-description">从一个想法，到一张属于你的作品。</p>
    </div>
  </aside>
</template>

<style scoped>
.login-artwork {
  position: relative;
  min-width: 0;
  min-height: 100dvh;
  overflow: hidden;
  color: #fff;
  background: #183b44;
}
.login-artwork-image,
.login-artwork-shade {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.login-artwork-image {
  object-fit: cover;
  object-position: 53% center;
}
.login-artwork-shade {
  background: linear-gradient(180deg, #06141826 0%, transparent 32%, #0614180a 50%, #051214d9 100%);
}
.login-artwork-brand {
  position: absolute;
  top: 38px;
  left: 40px;
  z-index: 1;
}
.login-artwork-copy {
  position: absolute;
  right: 40px;
  bottom: clamp(48px, 9vh, 100px);
  left: clamp(40px, 4vw, 64px);
  z-index: 1;
}
.login-artwork-eyebrow {
  margin: 0 0 20px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.25em;
}
.login-artwork-copy h2 {
  margin: 0;
  font-size: clamp(42px, 4.4vw, 68px);
  line-height: 1.28;
  font-weight: 550;
  letter-spacing: -0.035em;
}
.login-artwork-description {
  margin: 20px 0 0;
  color: #ffffffd6;
  font-size: 16px;
  line-height: 1.7;
}
</style>
