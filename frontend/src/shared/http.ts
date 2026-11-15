export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

function csrfToken() {
  const cookie = document.cookie.split('; ').find(item => item.startsWith('csrftoken='))
  return cookie ? decodeURIComponent(cookie.slice('csrftoken='.length)) : ''
}

export async function api<T>(
  path: string,
  body?: FormData | object,
  output: 'json' | 'blob' = 'json',
  method: 'GET' | 'POST' | 'PUT' | 'DELETE' = body === undefined ? 'GET' : 'POST',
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
    throw new ApiError(payload.error || `请求未能完成（${response.status}），请稍后重试。`, response.status)
  }
  if (response.status === 204) return undefined as T
  if (output === 'blob') {
    if (!response.headers.get('Content-Type')?.startsWith('image/png')) {
      throw new ApiError('服务未返回有效的 PNG 图片。', response.status)
    }
    return await response.blob() as T
  }
  return await response.json().catch(() => {
    throw new ApiError('服务返回的数据无法读取，请稍后重试。', response.status)
  }) as T
}
