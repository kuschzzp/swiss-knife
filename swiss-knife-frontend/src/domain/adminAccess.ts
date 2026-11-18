/** 后台访问纯状态机：身份未知或会话检查失败时，均不能误判为未登录并展示凭据表单。 */
export type AdminAccessState = 'checking' | 'unavailable' | 'redirecting' | 'authorized' | 'signin'

/** 根据会话确认结果与当前路由，明确区分检查中、重试、跳转、授权与登录状态。 */
export function adminAccessState(
  ready: boolean,
  error: string,
  isAdmin: boolean,
  isLoginRoute: boolean,
): AdminAccessState {
  if (!ready) return 'checking'
  if (error) return 'unavailable'
  if (isAdmin) return isLoginRoute ? 'redirecting' : 'authorized'
  return 'signin'
}
