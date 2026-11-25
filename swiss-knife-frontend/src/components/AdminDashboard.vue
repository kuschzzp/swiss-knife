<script setup lang="ts">
/** 运营概览的展示组件；将后端统计映射为趋势与状态图，不从图表反算业务配额。 */
import { computed } from 'vue'
import {
  IconArrowUpRight,
  IconChartAreaLine,
  IconCheck,
  IconClock,
  IconPhoto,
  IconServer2,
  IconUsers,
} from '@tabler/icons-vue'
import type { AdminOverview, AdminPolicy } from '../admin-api'
import { statusLabels } from '../api'
import AdminTrendChart from '../features/admin/components/charts/AdminTrendChart.vue'
import AdminStatusDonut from '../features/admin/components/charts/AdminStatusDonut.vue'
import AdminModelUsageChart from '../features/admin/components/charts/AdminModelUsageChart.vue'

const props = defineProps<{ overview: AdminOverview; policy: AdminPolicy }>()
const number = new Intl.NumberFormat('zh-CN')
const colors: Record<string, string> = {
  succeeded: '#477a6b',
  failed: '#bc7d7d',
  queued: '#b9c4c7',
  running: '#275565',
}
// 旧版接口或内存缓存可能仍含 uncertain；在展示边界合并，图例与圆环保持四种状态。
const statuses = computed(() =>
  (['queued', 'running', 'succeeded', 'failed'] as const).map((status) => ({
    status,
    count: props.overview.statuses.reduce(
      (sum, item) =>
        sum +
        (item.status === status || (status === 'failed' && item.status === 'uncertain')
          ? item.count
          : 0),
      0,
    ),
  })),
)
const total = computed(() => statuses.value.reduce((sum, item) => sum + item.count, 0))
const donutSegments = computed(() =>
  statuses.value
    .filter((item) => item.count)
    .map((item) => ({
      label: statusLabels[item.status],
      value: item.count,
      color: colors[item.status],
    })),
)
// 已消耗与已预留都占用今天可提交的额度，不能只显示已完成图片数。
const used = computed(() => props.overview.daily_site_used + props.overview.daily_site_reserved)
const usagePercent = computed(() =>
  props.policy.daily_site_limit
    ? Math.min(100, (used.value / props.policy.daily_site_limit) * 100)
    : 0,
)
const cards = computed(() => [
  {
    name: '累计用户',
    value: number.format(props.overview.users),
    icon: IconUsers,
    tone: 'blue',
    caption: '所有注册账号',
  },
  {
    name: '近 7 天出图',
    value: number.format(props.overview.total_images),
    icon: IconPhoto,
    tone: 'green',
    caption: '成功生成的图片张数',
  },
  {
    name: '近 7 天成功率',
    value:
      props.overview.success_rate === null ? '—' : `${props.overview.success_rate.toFixed(1)}%`,
    icon: IconCheck,
    tone: 'violet',
    caption: '按已结束的任务统计',
  },
  {
    name: '平均生成耗时',
    value:
      props.overview.average_duration_seconds === null
        ? '—'
        : `${Math.round(props.overview.average_duration_seconds)} 秒`,
    icon: IconClock,
    tone: 'amber',
    caption: '近 7 天已结束任务',
  },
])
</script>

<template>
  <div class="admin-metrics">
    <article
      v-for="(card, index) in cards"
      :key="card.name"
      :style="{ '--metric-delay': `${index * 35}ms` }"
    >
      <div class="admin-metric-heading">
        <span class="admin-symbol" :data-tone="card.tone"><component :is="card.icon" /></span>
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
            number.format(overview.trend.reduce((sum, day) => sum + day.submitted, 0))
          }}
          次提交</strong
        >
      </div>
      <div class="admin-trend-chart">
        <AdminTrendChart :trend="overview.trend" />
        <ul class="sr-only">
          <li
            v-for="day in overview.trend"
            :key="day.date"
            :aria-label="`${day.label}，成功 ${day.succeeded}，失败 ${day.failed}，提交 ${day.submitted}，出图 ${day.images}`"
          >
            {{ day.date }}：成功 {{ day.succeeded }}，失败 {{ day.failed }}，提交
            {{ day.submitted }}，出图 {{ day.images }}
          </li>
        </ul>
      </div>
    </section>
    <section class="admin-panel admin-status-panel">
      <header class="admin-panel-header">
        <h2>任务状态分布</h2>
        <span class="admin-chart-period">近 7 天</span>
      </header>
      <div class="admin-donut-layout">
        <div class="admin-donut">
          <AdminStatusDonut :segments="donutSegments" />
          <div class="admin-donut-center">
            <strong>{{ number.format(total) }}</strong><span>任务总数</span>
          </div>
        </div>
        <ul class="admin-status-legend">
          <li v-for="item in statuses" :key="item.status">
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
      <div v-else class="admin-model-usage">
        <AdminModelUsageChart :usage="overview.model_usage" />
      </div>
    </section>
    <section class="admin-panel admin-panel-inset">
      <header class="admin-panel-header">
        <h2>今日运行</h2>
        <RouterLink class="admin-inline-link" :to="{ name: 'admin', query: { tab: 'jobs' } }"
          >查看任务 <IconArrowUpRight
        /></RouterLink>
      </header>
      <div class="admin-runtime-grid">
        <div>
          <strong>{{ overview.queued }}</strong><span>排队中</span>
        </div>
        <div>
          <strong>{{ overview.running }}</strong><span>生成中</span>
        </div>
        <div>
          <strong>{{ overview.succeeded_today }}</strong><span>今日完成</span>
        </div>
        <div>
          <strong>{{ overview.failed_today }}</strong><span>今日失败</span>
        </div>
      </div>
      <div class="admin-usage-heading">
        <span>普通用户每日站点额度</span><strong>{{ used }} / {{ policy.daily_site_limit }}</strong>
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
        ><RouterLink :to="{ name: 'admin', query: { tab: 'policy' } }">调整配额</RouterLink>
      </div>
    </section>
  </div>
</template>
