/**
 * 统一同源HTTP客户端：负责CSRF、超时、JSON/图片解码及可识别的状态码异常。
 * 业务模块只提供相对API路径，不自行维护认证Cookie或复制响应错误解析。
 */
import { diagnosticRequestId, reportApiFailure } from './diagnostics.ts'
import type { ApiFailureReason } from './diagnostics.ts'

export class ApiError extends Error {
  readonly status: number
  readonly requestId: string | undefined

  constructor(message: string, status: number, requestId?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.requestId = diagnosticRequestId(requestId)
  }
}

/** CSRF Cookie不是登录凭据；变更请求必须同时携带该值，服务端再检查同源与会话。 */
function csrfToken() {
  const cookie = document.cookie.split('; ').find((item) => item.startsWith('csrftoken='))
  return cookie ? decodeURIComponent(cookie.slice('csrftoken='.length)) : ''
}

/**
 * body存在时默认POST，否则默认GET；显式method用于PUT/PATCH/DELETE。
 * FormData由浏览器设置边界；图片工具仅接收PNG，参考图另外允许JPEG/WebP。
 */
export async function api<T>(
  path: string,
  body?: FormData | object,
  output: 'json' | 'blob' | 'image' = 'json',
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' = body === undefined ? 'GET' : 'POST',
  timeoutMs?: number,
): Promise<T> {
  const started = performance.now()
  let requestId: string | undefined
  const diagnose = (status: number, reason: ApiFailureReason) =>
    reportApiFailure({
      method,
      path,
      status,
      requestId,
      durationMs: performance.now() - started,
      reason,
    })
  const headers = new Headers({
    Accept:
      output === 'image'
        ? 'image/png,image/jpeg,image/webp'
        : output === 'blob'
          ? 'image/png'
          : 'application/json',
  })
  const form = body instanceof FormData
  if (method !== 'GET') headers.set('X-CSRFToken', csrfToken())
  if (body !== undefined && !form) headers.set('Content-Type', 'application/json')

  const response = await fetch(`/api/${path}`, {
    method,
    credentials: 'same-origin',
    signal: AbortSignal.timeout(
      timeoutMs ?? (output === 'blob' ? 180_000 : output === 'image' ? 45_000 : 30_000),
    ),
    headers,
    body: form ? body : body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => {
    diagnose(0, 'network')
    throw new ApiError('连接中断，请检查网络后重试。', 0)
  })
  requestId = diagnosticRequestId(response.headers.get('X-Request-ID'))

  if (!response.ok) {
    const payload: { error?: string } | null = await response.json().catch(() => null)
    diagnose(response.status, 'http')
    throw new ApiError(
      (typeof payload?.error === 'string' && payload.error) ||
        `请求未能完成（${response.status}），请稍后重试。`,
      response.status,
      requestId,
    )
  }
  if (response.status === 204) return undefined as T
  if (output !== 'json') {
    const contentType = response.headers.get('Content-Type')?.split(';')[0]?.trim()
    if (
      output === 'blob'
        ? contentType !== 'image/png'
        : !['image/png', 'image/jpeg', 'image/webp'].includes(contentType ?? '')
    ) {
      diagnose(response.status, 'invalid_content_type')
      throw new ApiError(
        output === 'blob' ? '服务未返回有效的 PNG 图片。' : '服务未返回有效的参考图片。',
        response.status,
        requestId,
      )
    }
    return (await response.blob().catch((error: unknown) => {
      diagnose(response.status, 'response_read')
      throw error
    })) as T
  }
  return (await response.json().catch(() => {
    diagnose(response.status, 'invalid_json')
    throw new ApiError('服务返回的数据无法读取，请稍后重试。', response.status, requestId)
  })) as T
}
