/**
 * 前端启动入口：安装路由与设计样式，初始路由解析完成后再挂载应用。
 */
import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './design-tokens.css'
import './style.css'

const app = createApp(App).use(router)
// 先解析初始路由再选择后台或工作台外壳，避免后台登录页短暂闪现前台导航。
void router.isReady().then(() => app.mount('#app'))
