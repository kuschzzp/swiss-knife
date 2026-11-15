<script setup lang="ts">
import { computed, ref } from "vue";
import {
  IconArrowUpRight,
  IconChartAreaLine,
  IconCheck,
  IconClock,
  IconPhoto,
  IconServer2,
  IconUsers,
} from "@tabler/icons-vue";
import type { AdminOverview, AdminPolicy } from "../admin-api";
import { statusLabels } from "../api";

const props = defineProps<{ overview: AdminOverview; policy: AdminPolicy }>();
const hover = ref<number | null>(null);
const number = new Intl.NumberFormat("zh-CN");
const colors: Record<string, string> = {
  succeeded: "#2a9d82",
  failed: "#e77587",
  uncertain: "#d5a146",
  queued: "#7da2e5",
  running: "#4d63d8",
};
const total = computed(() =>
  props.overview.statuses.reduce((sum, item) => sum + item.count, 0),
);
const peak = computed(() =>
  Math.max(
    1,
    ...props.overview.trend.flatMap((day) => [
      day.succeeded,
      day.failed,
      day.submitted,
    ]),
  ),
);
const points = computed(() =>
  props.overview.trend.map((day, index) => ({
    ...day,
    x: 38 + (index * 624) / Math.max(1, props.overview.trend.length - 1),
    y: 172 - (day.succeeded / peak.value) * 134,
  })),
);
const line = computed(() =>
  points.value.map((point) => `${point.x},${point.y}`).join(" "),
);
const area = computed(() =>
  points.value.length
    ? `M${points.value[0].x},172 L${line.value.replaceAll(" ", " L")} L${points.value[points.value.length - 1].x},172 Z`
    : "",
);
const segments = computed(() => {
  let offset = 0;
  return props.overview.statuses
    .filter((item) => item.count)
    .map((item) => {
      const length = total.value ? (item.count / total.value) * 100 : 0;
      const result = {
        ...item,
        color: colors[item.status],
        dash: `${length} ${100 - length}`,
        offset: -offset,
      };
      offset += length;
      return result;
    });
});
const used = computed(
  () => props.overview.daily_site_used + props.overview.daily_site_reserved,
);
const usagePercent = computed(() =>
  props.policy.daily_site_limit
    ? Math.min(100, (used.value / props.policy.daily_site_limit) * 100)
    : 0,
);
const cards = computed(() => [
  {
    name: "累计用户",
    value: number.format(props.overview.users),
    icon: IconUsers,
    tone: "blue",
    caption: "已注册账号",
  },
  {
    name: "近 7 天出图",
    value: number.format(props.overview.total_images),
    icon: IconPhoto,
    tone: "green",
    caption: "成功保存的图片",
  },
  {
    name: "近 7 天成功率",
    value:
      props.overview.success_rate === null
        ? "—"
        : `${props.overview.success_rate.toFixed(1)}%`,
    icon: IconCheck,
    tone: "violet",
    caption: "已结束生成任务",
  },
  {
    name: "平均生成耗时",
    value:
      props.overview.average_duration_seconds === null
        ? "—"
        : `${Math.round(props.overview.average_duration_seconds)} 秒`,
    icon: IconClock,
    tone: "amber",
    caption: "已结束任务平均耗时",
  },
]);
</script>

<template>
  <div class="admin-metrics">
    <article
      v-for="(card, index) in cards"
      :key="card.name"
      :style="{ '--metric-delay': `${index * 35}ms` }"
    >
      <div class="admin-metric-heading">
        <span class="admin-symbol" :data-tone="card.tone"
          ><component :is="card.icon"
        /></span>
        <h2>{{ card.name }}</h2>
      </div>
      <strong>{{ card.value }}</strong>
      <p class="admin-metric-caption">{{ card.caption }}</p>
    </article>
  </div>
  <div class="admin-chart-grid">
    <section class="admin-panel admin-trend-panel">
      <header class="admin-panel-header">
        <h2><IconChartAreaLine /> 生成趋势</h2>
        <span class="admin-chart-period">最近 7 天 · 北京时间</span>
      </header>
      <div class="admin-chart-legend">
        <span><i class="chart-key chart-success"></i>成功任务</span
        ><span><i class="chart-key chart-failed"></i>失败任务</span
        ><strong
          >{{
            number.format(
              overview.trend.reduce((sum, day) => sum + day.submitted, 0),
            )
          }}
          次提交</strong
        >
      </div>
      <div class="admin-trend-chart">
        <svg
          viewBox="0 0 700 220"
          role="img"
          aria-label="近七天成功与失败任务趋势"
        >
          <defs>
            <linearGradient id="admin-trend-fill" x1="0" y1="0" x2="0" y2="1">
              <stop stop-color="#1677ff" stop-opacity=".28" />
              <stop offset="1" stop-color="#1677ff" stop-opacity=".015" />
            </linearGradient>
          </defs>
          <g v-for="fraction in [0, 0.5, 1]" :key="fraction">
            <line
              x1="38"
              x2="662"
              :y1="172 - fraction * 134"
              :y2="172 - fraction * 134"
              stroke="#efeff2"
              stroke-dasharray="4 5"
            />
            <text
              x="28"
              :y="176 - fraction * 134"
              text-anchor="end"
              class="chart-label"
            >
              {{ Math.round(peak * fraction) }}
            </text>
          </g>
          <path :d="area" fill="url(#admin-trend-fill)" />
          <polyline
            :points="line"
            fill="none"
            stroke="#1677ff"
            stroke-width="3"
            stroke-linecap="round"
            stroke-linejoin="round"
            class="admin-chart-path"
          />
          <g v-for="(point, index) in points" :key="point.date">
            <rect
              :x="point.x - 12"
              :y="172 - (point.failed / peak) * 134"
              width="24"
              :height="(point.failed / peak) * 134"
              rx="4"
              fill="#e67d8e"
              opacity=".68"
            />
            <circle
              :cx="point.x"
              :cy="point.y"
              r="4"
              fill="#fff"
              stroke="#1677ff"
              stroke-width="2"
            />
            <text :x="point.x" y="205" text-anchor="middle" class="chart-label">
              {{ point.label }}
            </text>
            <rect
              :x="point.x - 22"
              y="22"
              width="44"
              height="160"
              rx="8"
              fill="transparent"
              class="admin-chart-hit"
              tabindex="0"
              :aria-label="`${point.label}，成功 ${point.succeeded}，失败 ${point.failed}，提交 ${point.submitted}，出图 ${point.images}`"
              @pointerenter="hover = index"
              @pointerleave="hover = null"
              @focus="hover = index"
              @blur="hover = null"
            />
          </g>
        </svg>
        <div
          v-if="hover !== null && points[hover]"
          class="admin-chart-tooltip"
          role="status"
        >
          <strong>{{ points[hover].date }}</strong
          ><span
            >成功 {{ points[hover].succeeded }} · 失败
            {{ points[hover].failed }} · 出图 {{ points[hover].images }}</span
          >
        </div>
      </div>
    </section>
    <section class="admin-panel admin-status-panel">
      <header class="admin-panel-header">
        <h2>任务状态分布</h2>
        <span class="admin-chart-period">近 7 天</span>
      </header>
      <div class="admin-donut-layout">
        <div class="admin-donut">
          <svg viewBox="0 0 140 140" aria-hidden="true">
            <circle
              cx="70"
              cy="70"
              r="52"
              fill="none"
              stroke="#f1f1f4"
              stroke-width="14"
            />
            <circle
              v-for="segment in segments"
              :key="segment.status"
              cx="70"
              cy="70"
              r="52"
              fill="none"
              :stroke="segment.color"
              stroke-width="14"
              pathLength="100"
              :stroke-dasharray="segment.dash"
              :stroke-dashoffset="segment.offset"
              transform="rotate(-90 70 70)"
            />
          </svg>
          <div>
            <strong>{{ number.format(total) }}</strong
            ><span>任务总数</span>
          </div>
        </div>
        <ul class="admin-status-legend">
          <li v-for="item in overview.statuses" :key="item.status">
            <span
              ><i :style="{ background: colors[item.status] }"></i
              >{{ statusLabels[item.status] }}</span
            ><strong>{{ number.format(item.count) }}</strong>
          </li>
        </ul>
      </div>
    </section>
  </div>
  <div class="admin-bottom-grid">
    <section class="admin-panel admin-panel-inset">
      <header class="admin-panel-header">
        <h2>模型使用</h2>
        <span class="admin-chart-period">近 7 天任务数</span>
      </header>
      <div v-if="!overview.model_usage.length" class="admin-chart-empty">
        <IconPhoto /> 产生任务后显示模型用量
      </div>
      <div v-else class="admin-model-bars">
        <div v-for="item in overview.model_usage" :key="item.model">
          <div>
            <span>{{ item.model }}</span
            ><strong>{{ item.count }}</strong>
          </div>
          <div class="admin-model-track">
            <span
              :style="{
                width: `${(item.count / Math.max(1, ...overview.model_usage.map((row) => row.count))) * 100}%`,
              }"
            ></span>
          </div>
        </div>
      </div>
    </section>
    <section class="admin-panel admin-panel-inset">
      <header class="admin-panel-header">
        <h2>今日运行</h2>
        <RouterLink
          class="admin-inline-link"
          :to="{ name: 'admin', query: { tab: 'jobs' } }"
          >查看任务 <IconArrowUpRight
        /></RouterLink>
      </header>
      <div class="admin-runtime-grid">
        <div>
          <strong>{{ overview.queued }}</strong
          ><span>排队中</span>
        </div>
        <div>
          <strong>{{ overview.running }}</strong
          ><span>生成中</span>
        </div>
        <div>
          <strong>{{ overview.succeeded_today }}</strong
          ><span>今日完成</span>
        </div>
        <div>
          <strong>{{ overview.failed_today }}</strong
          ><span>今日失败</span>
        </div>
      </div>
      <div class="admin-usage-heading">
        <span>普通用户每日站点额度</span
        ><strong>{{ used }} / {{ policy.daily_site_limit }}</strong>
      </div>
      <div
        class="admin-meter"
        role="meter"
        aria-label="站点每日配额用量"
        :aria-valuenow="used"
        :aria-valuemax="policy.daily_site_limit || 1"
        aria-valuemin="0"
      >
        <span :style="{ width: `${usagePercent}%` }"></span>
      </div>
      <div class="admin-runtime-footer">
        <span><IconServer2 /> {{ overview.channels }} 个渠道</span
        ><span>{{ overview.models }} 个配置模型</span
        ><RouterLink :to="{ name: 'admin', query: { tab: 'policy' } }"
          >调整配额</RouterLink
        >
      </div>
    </section>
  </div>
</template>
