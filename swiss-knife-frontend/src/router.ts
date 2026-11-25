/**
 * 页面路由组合入口。后台与素材工具按需加载，业务状态由页面对应的功能模块管理。
 */
import { createRouter, createWebHistory } from 'vue-router'
import WorkspaceView from './views/WorkspaceView.vue'
import HistoryView from './views/HistoryView.vue'
import ToolView from './views/ToolView.vue'

import { operations } from './features/tools/operations'

// 保留旧导出位置，现有调用者可以逐步迁移到功能模块。
export { operations } from './features/tools/operations'
export type { Operation } from './features/tools/operations'

const AdminAccess = () => import('./views/AdminAccess.vue')
const LibraryView = () => import('./views/LibraryView.vue')
const PosesView = () => import('./views/PosesView.vue')
const AuthView = () => import('./views/AuthView.vue')

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: { name: 'workspace' } },
    {
      path: '/profile',
      name: 'profile',
      component: () => import('./views/ProfileView.vue'),
      meta: { title: '个人中心' },
    },
    { path: '/login', name: 'login', component: AuthView, meta: { title: '登录', auth: true } },
    {
      path: '/register',
      name: 'register',
      component: AuthView,
      meta: { title: '注册', auth: true },
    },
    {
      path: '/create/:id?',
      name: 'workspace',
      component: WorkspaceView,
      meta: { title: '图片生成' },
    },
    {
      path: '/templates',
      name: 'templates',
      redirect: { name: 'library' },
      meta: { title: '提示词模板' },
    },
    { path: '/library', name: 'library', component: LibraryView, meta: { title: '灵感素材' } },
    { path: '/poses', name: 'poses', component: PosesView, meta: { title: '姿势参考' } },
    { path: '/history', name: 'history', component: HistoryView, meta: { title: '生成记录' } },
    {
      path: '/admin',
      name: 'admin',
      component: AdminAccess,
      meta: { title: '管理后台', admin: true },
    },
    {
      path: '/admin/login',
      name: 'admin-login',
      component: AdminAccess,
      meta: { title: '管理员登录', admin: true },
    },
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

let navigationCount = 0
router.afterEach((route) => {
  navigationCount += 1
  document.title = `${route.meta.title || '图片生成'} · 依墨`
})

/** 是否仍处于整页加载后的首次导航；用于区分浏览器刷新与站内跳转。 */
export function isInitialLoad() {
  return navigationCount <= 1
}

export default router
