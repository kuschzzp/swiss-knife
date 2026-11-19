/** 后台同源 HTTP 入口；复用统一认证、CSRF、超时与错误处理，仅补充 admin 路径前缀。 */
import { api } from '../../shared/http.ts'

export function adminApi<T>(
  path: string,
  method: 'GET' | 'POST' | 'PUT' | 'DELETE' = 'GET',
  body?: object | FormData,
  timeoutMs?: number,
) {
  return api<T>(`admin/${path}`, body, 'json', method, timeoutMs)
}
