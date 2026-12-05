<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'
import StudioDialog from './StudioDialog.vue'

/** 管理员任务详情的只读弹窗；离开页面后忽略未完成请求，并恢复原触发器焦点。 */
import { onMounted, onUnmounted, ref } from 'vue'
import { IconCopy, IconDownload, IconHistory, IconLoader2, IconPhoto } from '@tabler/icons-vue'
import { adminApi } from '../admin-api'
import type { AdminJob } from '../admin-api'
import { statusLabels } from '../api'
import { usageSummary } from '../domain/usage'
import MarkdownContent from './MarkdownContent.vue'
import JobFailureReason from './JobFailureReason.vue'

const props = defineProps<{ id: string }>()
const emit = defineEmits<{ close: [] }>()
const visible = ref(false)
const record = ref<AdminJob | null>(null)
const loading = ref(true)
const error = ref('')
const copied = ref(false)
let live = true
let opener: HTMLElement | null = null
/** 任务详情只读；live 标记避免关闭弹窗后迟到响应更新已销毁页面。 */
async function load() {
  loading.value = true
  error.value = ''
  try {
    const job = await adminApi<AdminJob>(`jobs/${props.id}/`)
    if (live) record.value = job
  } catch (cause) {
    if (live) error.value = cause instanceof Error ? cause.message : '无法读取任务详情。'
  } finally {
    if (live) loading.value = false
  }
}
async function copy() {
  if (!record.value) return
  try {
    if (!navigator.clipboard) throw new Error('unsupported')
    await navigator.clipboard.writeText(record.value.prompt)
    copied.value = true
  } catch {
    error.value = '当前浏览器无法复制，请在提示词区域选择并复制文字。'
  }
}
onMounted(() => {
  opener = document.activeElement as HTMLElement
  visible.value = true
  void load()
})
function handleClose() {
  visible.value = false
  emit('close')
}
onUnmounted(() => {
  live = false
  if (opener?.isConnected) opener.focus()
})

useErrorToast(error)
</script>

<template>
  <StudioDialog
    v-model="visible"
    title="任务详情"
    append-to-body
    class="task-detail-dialog admin-job-detail"
    width="960px"
    align-center
    @close="handleClose"
  >
    <template #header>
      <div class="admin-dialog-title">
        <span class="admin-symbol"><IconHistory /></span>
        <h2>任务详情</h2>
        <span v-if="record" class="admin-badge" :data-state="record.status">{{
          statusLabels[record.status]
        }}</span>
      </div>
    </template>
    <div class="admin-dialog-body">
      <div v-if="loading" class="admin-loading" role="status">
        <IconLoader2 class="admin-spin" /> 正在读取详情
      </div>
      <template v-else-if="record">
        <div class="admin-task-identity">
          <strong>{{ record.model_name }}</strong><code>{{ record.id }}</code>
        </div>
        <div v-if="record.images.length" class="admin-task-images">
          <figure v-for="(image, index) in record.images" :key="image.id">
            <a
              :href="image.url"
              target="_blank"
              rel="noopener"
              :aria-label="`打开结果图 ${index + 1}`"
              ><img :src="image.url" :alt="`生成结果 ${index + 1}`"
            /></a>
            <figcaption>
              结果 {{ index + 1
              }}<a class="admin-inline-link" :href="image.download_url" download
                ><IconDownload /> 下载原图</a
              >
            </figcaption>
          </figure>
        </div>
        <div v-else class="admin-task-no-image">
          <IconPhoto /><span>{{
            record.status === 'succeeded' ? '结果图片已不可用' : '该任务尚无生成结果'
          }}</span>
        </div>
        <dl class="admin-task-properties">
          <div>
            <dt>提交账号</dt>
            <dd>{{ record.username }}</dd>
          </div>
          <div>
            <dt>执行渠道</dt>
            <dd>{{ record.channel_name || '历史记录未保存渠道名称' }}</dd>
          </div>
          <div>
            <dt>上游模型</dt>
            <dd>{{ record.upstream_model }}</dd>
          </div>
          <div>
            <dt>请求尺寸</dt>
            <dd>{{ record.size }}</dd>
          </div>
          <div>
            <dt>生成张数</dt>
            <dd>{{ record.actual_count }} / {{ record.count }}</dd>
          </div>
          <div>
            <dt>画面质量</dt>
            <dd>
              {{
                {
                  auto: '自动',
                  low: '低',
                  medium: '中',
                  high: '高',
                  xhigh: '超高',
                  max: '最高',
                }[record.quality || 'auto']
              }}
            </dd>
          </div>
          <div>
            <dt>背景</dt>
            <dd>
              {{
                { auto: '自动', opaque: '不透明', transparent: '透明' }[record.background || 'auto']
              }}
            </dd>
          </div>
          <div>
            <dt>参考图</dt>
            <dd>{{ record.has_reference ? '已使用' : '未使用' }}</dd>
          </div>
          <div v-if="usageSummary(record.usage)">
            <dt>上游用量</dt>
            <dd>{{ usageSummary(record.usage) }}</dd>
          </div>
          <div>
            <dt>任务耗时</dt>
            <dd>
              {{
                record.duration_seconds === null ? '—' : `${record.duration_seconds.toFixed(1)} 秒`
              }}
            </dd>
          </div>
          <div>
            <dt>额度结算</dt>
            <dd>
              {{
                record.quota_exempt
                  ? '管理员免额'
                  : record.status === 'failed' || record.status === 'uncertain'
                    ? '已退回预占'
                    : record.status === 'succeeded'
                      ? `按 ${record.actual_count} 张结算`
                      : '额度已预占'
              }}
            </dd>
          </div>
        </dl>
        <section class="admin-task-timeline" aria-label="任务时间线">
          <div><i></i><span>提交任务</span><StudioTime :value="record.created_at" /></div>
          <div :class="{ pending: !record.started_at }">
            <i></i><span>开始生成</span
            ><StudioTime :value="record.started_at" placeholder="等待处理" />
          </div>
          <div :class="{ pending: !record.finished_at }">
            <i></i><span>任务结束</span
            ><StudioTime :value="record.finished_at" placeholder="尚未结束" />
          </div>
          <div v-if="record.expires_at">
            <i></i><span>保存到期</span><StudioTime :value="record.expires_at" />
          </div>
        </section>
        <JobFailureReason
          v-if="record.error || record.status === 'failed' || record.status === 'uncertain'"
          :error="record.error"
        />
        <section class="admin-task-prompt">
          <header>
            <h3>完整提示词</h3>
          </header>
          <p v-if="copied" class="admin-copy-status" role="status">提示词已复制到剪贴板。</p>
          <MarkdownContent :content="record.prompt" />
        </section>
      </template>
      <ElButton v-else-if="error" @click="load">重试</ElButton>
    </div>
    <template #footer>
      <ElButton type="primary" :disabled="!record || loading" @click="copy">
        <IconCopy /> {{ copied ? '已复制' : '复制提示词' }}
      </ElButton>
    </template>
  </StudioDialog>
</template>

<style>
.admin-job-detail .admin-dialog-body {
  display: flex;
  flex-direction: column;
  gap: 22px;
  padding: 0;
}
.admin-job-detail .admin-task-identity {
  margin: 0;
  gap: 6px 16px;
}
.admin-job-detail .admin-task-identity strong {
  font-size: 16px;
}
.admin-job-detail .admin-task-images {
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 200px), 1fr));
}
.admin-job-detail .admin-task-images img {
  height: 220px;
}
.admin-job-detail .admin-task-properties {
  gap: 16px;
  margin: 0;
  padding: 18px;
  border-radius: 10px;
  background: var(--panel);
}
.admin-job-detail .admin-task-properties dd {
  margin-top: 4px;
  font-size: 13px;
}
.admin-job-detail .admin-task-timeline {
  margin: 0;
  padding: 16px;
}
.admin-job-detail .admin-task-prompt {
  padding-top: 18px;
}
.admin-job-detail .admin-task-prompt > header {
  margin-bottom: 12px;
}
</style>
