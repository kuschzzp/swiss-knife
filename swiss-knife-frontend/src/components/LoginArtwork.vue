<script setup lang="ts">
/**
 * 登录页装饰性光学插画。
 * 密码隐藏时收拢光圈；用户主动暂停或系统要求减少动态时均停止动画。
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { IconPlayerPause, IconPlayerPlay, IconSparkles } from '@tabler/icons-vue'

const props = defineProps<{ passwordFocused: boolean; passwordVisible: boolean }>()
const paused = ref(false)
const reduced = ref(false)
const shutterClosed = computed(() => props.passwordFocused && !props.passwordVisible)
let preference: MediaQueryList | undefined
function syncPreference() {
  reduced.value = !!preference?.matches
}
onMounted(() => {
  preference = window.matchMedia('(prefers-reduced-motion: reduce)')
  syncPreference()
  preference.addEventListener('change', syncPreference)
})
onUnmounted(() => preference?.removeEventListener('change', syncPreference))
</script>

<template>
  <aside
    class="login-artwork"
    :class="{ 'motion-paused': paused || reduced, 'shutter-closed': shutterClosed }"
    aria-labelledby="login-art-title"
  >
    <div class="artwork-heading">
      <span class="artwork-eyebrow"><span></span> REFRACTION STUDIO</span>
      <h2 id="login-art-title">从一个想法，<br />到一张好图。</h2>
      <p>让灵感成像，让创作井然有序。</p>
    </div>
    <div class="optical-stage" aria-hidden="true">
      <div class="optical-grid"></div>
      <span class="optical-coordinate coordinate-top">01 / LIGHT IN</span>
      <span class="optical-coordinate coordinate-bottom">∞ / IDEAS OUT</span>
      <svg class="optical-drawing" viewBox="0 0 560 360" fill="none">
        <defs>
          <linearGradient
            id="login-prism-face"
            x1="184"
            y1="94"
            x2="362"
            y2="284"
            gradientUnits="userSpaceOnUse"
          >
            <stop stop-color="#ebf7ff" stop-opacity=".8" />
            <stop offset=".5" stop-color="#70afff" stop-opacity=".3" />
            <stop offset="1" stop-color="#858aff" stop-opacity=".7" />
          </linearGradient>
          <linearGradient
            id="login-prism-edge"
            x1="185"
            y1="96"
            x2="350"
            y2="278"
            gradientUnits="userSpaceOnUse"
          >
            <stop stop-color="#e3f8ff" />
            <stop offset=".5" stop-color="#9db8ff" />
            <stop offset="1" stop-color="#a3f2e8" />
          </linearGradient>
          <linearGradient id="login-beam-blue">
            <stop stop-color="#a8d6ff" />
            <stop offset="1" stop-color="#77aaff" stop-opacity="0" />
          </linearGradient>
          <linearGradient id="login-beam-pink">
            <stop stop-color="#d9c4ff" />
            <stop offset="1" stop-color="#e8a4cf" stop-opacity="0" />
          </linearGradient>
          <linearGradient id="login-beam-mint">
            <stop stop-color="#b4fff1" />
            <stop offset="1" stop-color="#7bdfd8" stop-opacity="0" />
          </linearGradient>
        </defs>
        <ellipse
          cx="280"
          cy="181"
          rx="144"
          ry="138"
          stroke="#b1ceff"
          stroke-opacity=".14"
          stroke-dasharray="3 7"
        />
        <ellipse cx="280" cy="181" rx="180" ry="173" stroke="#b1ceff" stroke-opacity=".06" />
        <path d="M0 181H245" stroke="#e6f3ff" stroke-opacity=".12" stroke-width="26" />
        <path class="incoming-light" d="M0 181H245" stroke="#eff9ff" stroke-width="2" />
        <g class="refracted-light">
          <path
            class="light-beam beam-blue"
            d="M290 181L560 76"
            stroke="url(#login-beam-blue)"
            stroke-width="32"
            stroke-opacity=".1"
          />
          <path
            class="light-beam beam-pink"
            d="M290 181L560 181"
            stroke="url(#login-beam-pink)"
            stroke-width="32"
            stroke-opacity=".08"
          />
          <path
            class="light-beam beam-mint"
            d="M290 181L560 286"
            stroke="url(#login-beam-mint)"
            stroke-width="32"
            stroke-opacity=".1"
          />
          <path
            class="light-beam beam-blue"
            d="M290 181L560 76"
            stroke="url(#login-beam-blue)"
            stroke-width="2"
          />
          <path
            class="light-beam beam-pink"
            d="M290 181L560 181"
            stroke="url(#login-beam-pink)"
            stroke-width="2"
          />
          <path
            class="light-beam beam-mint"
            d="M290 181L560 286"
            stroke="url(#login-beam-mint)"
            stroke-width="2"
          />
        </g>
        <g class="prism-object">
          <path
            d="M280 70L378 238L182 238Z"
            fill="url(#login-prism-face)"
            stroke="url(#login-prism-edge)"
            stroke-width="1.5"
          />
          <path d="M280 70V193L182 238M280 193L378 238" stroke="#e8f6ff" stroke-opacity=".4" />
          <path d="M280 89L362 231H198Z" stroke="#fff" stroke-opacity=".16" />
          <g class="prism-aperture">
            <circle
              cx="280"
              cy="181"
              r="28"
              fill="#172e53"
              fill-opacity=".75"
              stroke="#e4f5ff"
              stroke-opacity=".5"
            />
            <path
              d="M280 157L300.8 169V193L280 205L259.2 193V169Z"
              stroke="#e4f5ff"
              stroke-width="1.2"
            />
            <path
              d="M280 157L293 181M300.8 169L280 193M300.8 193H273M280 205L267 181M259.2 193L280 169M259.2 169H287"
              stroke="#e4f5ff"
              stroke-width="1.2"
            />
          </g>
        </g>
        <circle class="light-particle" cx="108" cy="181" r="3" fill="#fff" />
        <circle cx="423" cy="181" r="3" fill="#d5bdff" />
        <circle cx="147" cy="111" r="3" fill="#b7d9ff" fill-opacity=".5" />
        <path d="M414 274V286M408 280H420" stroke="#a3e8dd" stroke-opacity=".65" />
      </svg>
      <div class="artwork-caption">
        <IconSparkles /><span>{{
          shutterClosed ? '光圈已合拢，安心输入密码。' : '一点光，折出新的可能。'
        }}</span>
      </div>
    </div>
    <footer class="artwork-footer">
      <span>创作的幕后，也值得精心打理。</span>
      <button
        class="artwork-motion-toggle"
        type="button"
        :disabled="reduced"
        :aria-pressed="paused || reduced"
        :aria-label="reduced ? '已跟随系统关闭动画' : paused ? '播放折光动画' : '暂停折光动画'"
        @click="paused = !paused"
      >
        <component :is="paused || reduced ? IconPlayerPlay : IconPlayerPause" aria-hidden="true" />
        {{ reduced ? '静态展示' : paused ? '播放动画' : '暂停动画' }}
      </button>
    </footer>
  </aside>
</template>

<style scoped>
.login-artwork {
  --art-ink: #eaf1ff;
  position: relative;
  min-width: 0;
  display: flex;
  flex-direction: column;
  /* 顶部空间留给嵌入插画的品牌，不再依赖页面外部导航条。 */
  padding: 112px 40px 25px;
  overflow: hidden;
  color: var(--art-ink);
  background: radial-gradient(ellipse at 85% 35%, #27426966, transparent 60%), #13243f;
}
.artwork-heading,
.artwork-footer {
  position: relative;
  z-index: 1;
}
.artwork-eyebrow {
  display: flex;
  align-items: center;
  gap: 9px;
  color: #a9bfdf;
  font-size: 10px;
  font-weight: 550;
  letter-spacing: 0.16em;
}
.artwork-eyebrow > span {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #a2ded7;
  box-shadow: 0 0 12px #b3f8ef40;
}
.artwork-heading h2 {
  margin-top: 28px;
  font-size: clamp(30px, 3.2vw, 43px);
  line-height: 1.45;
  letter-spacing: 0.02em;
  font-weight: 550;
}
.artwork-heading p {
  margin-top: 14px;
  color: #abbdd6;
  font-size: 13px;
}
.optical-stage {
  position: relative;
  display: grid;
  align-items: center;
  flex: 1;
  min-height: 300px;
  margin: 8px -40px 16px;
}
.optical-grid {
  position: absolute;
  inset: 40px 0;
  background:
    linear-gradient(#bed6ff06 1px, transparent 1px),
    linear-gradient(90deg, #bed6ff06 1px, transparent 1px);
  background-size: 28px 28px;
  mask-image: radial-gradient(ellipse, black 10%, transparent 70%);
}
.optical-drawing {
  position: relative;
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 560 / 360;
  overflow: visible;
}
.optical-coordinate {
  position: absolute;
  z-index: 1;
  left: 40px;
  color: #8da6c7;
  font-family: ui-monospace, monospace;
  font-size: 9px;
  letter-spacing: 0.09em;
}
.coordinate-top {
  top: 36px;
}
.coordinate-bottom {
  bottom: 44px;
}
.prism-object {
  transform-origin: 280px 181px;
  animation: prism-breathe 7s ease-in-out infinite;
}
.prism-aperture {
  transform-origin: 280px 181px;
  transition:
    transform 0.5s ease,
    opacity 0.5s ease;
}
.shutter-closed .prism-aperture {
  transform: scale(0.35) rotate(60deg);
  opacity: 0.7;
}
.refracted-light {
  transform-origin: 290px 181px;
  transition:
    opacity 0.4s ease,
    transform 0.4s ease;
}
.shutter-closed .refracted-light {
  opacity: 0.3;
  transform: scaleY(0.3);
}
.light-beam {
  animation: refraction-beam 5s ease-in-out infinite;
}
.beam-pink {
  animation-delay: 0.3s;
}
.beam-mint {
  animation-delay: 0.6s;
}
.light-particle {
  animation: incoming-particle 5s ease-in-out infinite;
}
.artwork-caption {
  position: absolute;
  display: flex;
  align-items: center;
  gap: 7px;
  left: 40px;
  right: 40px;
  bottom: 4px;
  color: #b7c9e2;
  font-size: 11px;
}
.artwork-caption svg {
  width: 13px;
  height: 13px;
  color: #a9dad7;
  flex: none;
}
.artwork-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 18px;
  border-top: 1px solid #ffffff14;
  color: #a8b9cf;
  font-size: 10px;
}
.artwork-motion-toggle {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px;
  border: 0;
  border-radius: 7px;
  color: #c5d5ea;
  background: transparent;
  font-size: 10px;
}
.artwork-motion-toggle:hover:not(:disabled) {
  background: #ffffff0d;
}
.artwork-motion-toggle svg {
  width: 12px;
  height: 12px;
}
.artwork-motion-toggle:focus-visible {
  outline: 2px solid #b3d8ff;
  outline-offset: 2px;
}
.artwork-motion-toggle:disabled {
  cursor: default;
}
.motion-paused :is(.prism-object, .light-beam, .light-particle) {
  animation-play-state: paused;
}
@keyframes prism-breathe {
  50% {
    transform: rotate(4deg);
  }
}
@keyframes refraction-beam {
  0%,
  100% {
    opacity: 0.45;
  }
  45%,
  65% {
    opacity: 1;
  }
}
@keyframes incoming-particle {
  0%,
  15% {
    transform: translateX(-115px);
    opacity: 0;
  }
  25% {
    opacity: 1;
  }
  65%,
  100% {
    transform: translateX(145px);
    opacity: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .prism-object,
  .light-beam,
  .light-particle {
    animation: none;
  }
  .prism-aperture,
  .refracted-light {
    transition: none;
  }
  .light-particle {
    display: none;
  }
}
</style>
