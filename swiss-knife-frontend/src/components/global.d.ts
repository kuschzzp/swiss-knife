/** 与 main.ts 中的全局注册保持一致，供模板类型检查和编辑器使用。 */
export {}

declare module 'vue' {
  export interface GlobalComponents {
    StudioForm: (typeof import('./StudioForm.vue'))['default']
    StudioTime: (typeof import('./StudioTime.vue'))['default']
  }
}
