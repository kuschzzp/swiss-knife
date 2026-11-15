import { createRouter, createWebHistory } from 'vue-router'
import WorkspaceView from './views/WorkspaceView.vue'
import HistoryView from './views/HistoryView.vue'
import TemplatesView from './views/TemplatesView.vue'
import ToolView from './views/ToolView.vue'

export const operations = {
  'remove-background': { title: '背景抠图', action: '开始抠图', filename: '折光-透明背景.png', description: '分离主体与背景，导出带透明通道的 PNG。' },
  upscale: { title: '图片放大', action: '开始放大', filename: '折光-放大.png', description: '等比放大图像，适用于需要更高分辨率的场景。' },
  enhance: { title: '图片增强', action: '开始增强', filename: '折光-增强.png', description: '优化图片的对比度、锐度和色彩。' },
} as const

export type Operation = keyof typeof operations

const AdminAccess = () => import('./views/AdminAccess.vue')

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: { name: 'workspace' } },
    { path: '/create/:id?', name: 'workspace', component: WorkspaceView, meta: { title: '图片生成' } },
    { path: '/templates', name: 'templates', component: TemplatesView, meta: { title: '提示词模板' } },
    { path: '/history', name: 'history', component: HistoryView, meta: { title: '生成记录' } },
    { path: '/admin', name: 'admin', component: AdminAccess, meta: { title: '管理后台', admin: true } },
    { path: '/admin/login', name: 'admin-login', component: AdminAccess, meta: { title: '管理员登录', admin: true } },
    ...Object.entries(operations).map(([operation, config]) => ({
      path: `/tools/${operation}`,
      name: operation,
      component: ToolView,
      props: { operation },
      meta: { title: config.title },
    })),
    { path: '/:unknown(.*)*', redirect: { name: 'workspace' } },
  ],
})

router.afterEach(route => {
  document.title = `${route.meta.title || '图片生成'} · 折光`
})

export default router
