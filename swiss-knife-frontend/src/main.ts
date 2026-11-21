/**
 * 前端启动入口：安装路由与设计样式，初始路由解析完成后再挂载应用。
 */
import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { reportUiFailure } from './shared/diagnostics'
import { toastError } from './shared/toasts'
import './design-tokens.css'
import './style.css'

const app = createApp(App).use(router)
// 只记录安全的类型与调用位置，不把Vue组件实例、表单内容或原始异常交给console。
app.config.errorHandler = (error, _instance, info) => {
  reportUiFailure(error, info)
  toastError('页面操作遇到异常，请刷新后重试。')
}
router.onError((error) => {
  reportUiFailure(error, 'async component loader')
  toastError('页面暂时无法加载，请刷新后重试。')
})
// 先解析初始路由再选择后台或工作台外壳，避免后台登录页短暂闪现前台导航。
void router.isReady().then(
  () => app.mount('#app'),
  () => app.mount('#app'), // 初始路由失败也挂载公共消息容器，避免只留下空白页。
)
