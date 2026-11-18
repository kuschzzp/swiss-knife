/** 后台 API 的兼容导出入口；真实类型和请求实现位于 features/admin，避免页面维护重复定义。 */
export * from './features/admin/types'
export { adminApi } from './features/admin/service'
