/**
 * 统一同源HTTP客户端：负责CSRF、超时、JSON/图片解码及可识别的状态码异常。
 * 业务模块只提供相对API路径，不自行维护认证Cookie或复制响应错误解析。
 */
export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

/** CSRF Cookie不是登录凭据；变更请求必须同时携带该值，服务端再检查同源与会话。 */
function csrfToken() {
  const cookie = document.cookie.split('; ').find((item) => item.startsWith('csrftoken='))
  return cookie ? decodeURIComponent(cookie.slice('csrftoken='.length)) : ''
}

/**
 * body存在时默认POST，否则默认GET；显式method用于PUT/PATCH/DELETE。
 * FormData交由浏览器设置multipart边界，图片工具的Blob响应必须确认为PNG。
 */
export async function api<T>(
  path: string,
  body?: FormData | object,
  output: 'json' | 'blob' = 'json',
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' = body === undefined ? 'GET' : 'POST',
): Promise<T> {
  const headers = new Headers({ Accept: output === 'blob' ? 'image/png' : 'application/json' })
  const form = body instanceof FormData
  if (method !== 'GET') headers.set('X-CSRFToken', csrfToken())
  if (body !== undefined && !form) headers.set('Content-Type', 'application/json')

  const response = await fetch(`/api/${path}`, {
    method,
    credentials: 'same-origin',
    signal: AbortSignal.timeout(output === 'blob' ? 180_000 : 30_000),
    headers,
    body: form ? body : body === undefined ? undefined : JSON.stringify(body),
  }).catch(() => {
    throw new ApiError('连接中断，请检查网络后重试。', 0)
  })

  if (!response.ok) {
    const payload: { error?: string } = await response.json().catch(() => ({}))
    throw new ApiError(
      payload.error || `请求未能完成（${response.status}），请稍后重试。`,
      response.status,
    )
  }
  if (response.status === 204) return undefined as T
  if (output === 'blob') {
    if (!response.headers.get('Content-Type')?.startsWith('image/png')) {
      throw new ApiError('服务未返回有效的 PNG 图片。', response.status)
    }
    return (await response.blob()) as T
  }
  return (await response.json().catch(() => {
    throw new ApiError('服务返回的数据无法读取，请稍后重试。', response.status)
  })) as T
}
