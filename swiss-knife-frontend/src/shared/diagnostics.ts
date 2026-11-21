/**
 * 浏览器控制台诊断边界：只输出排障需要的白名单字段。
 * 原始异常、组件、请求体与响应体都不得传给 console，避免意外展开敏感输入。
 */
type DiagnosticSink = Pick<Console, 'warn' | 'error'>

export type ApiFailureReason =
  'network' | 'http' | 'invalid_content_type' | 'invalid_json' | 'response_read'

type ApiFailure = {
  method: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  path: string
  status: number
  requestId?: string
  durationMs: number
  reason: ApiFailureReason
}

/** 只接受后端生成的 UUID/十六进制请求编号，不把任意响应头当作日志内容。 */
export function diagnosticRequestId(value: string | null | undefined): string | undefined {
  return value && /^(?:[a-f\d]{32}|[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12})$/i.test(value)
    ? value
    : undefined
}

/** 只保留接口路径；查询参数可能包含搜索词、提示词或临时令牌，必须整体丢弃。 */
function diagnosticPath(path: string): string {
  return `/api/${path}`
    .split(/[?#]/, 1)[0]!
    .replace(/[\u0000-\u001f\u007f-\u009f]/g, '')
    .replace(/\b(?:sk|gh[pousr])[-_][a-z\d_-]{12,}/gi, '[redacted]')
    .slice(0, 200)
}

/** 日志组件自身出错也不能中断请求错误处理或页面错误恢复。 */
function emit(sink: DiagnosticSink, level: 'warn' | 'error', fields: object): void {
  try {
    sink[level]('[依墨]', fields)
  } catch {
    // 浏览器扩展可能替换 console；保持原业务异常的传播，不再递归写日志。
  }
}

/** 一次失败请求只产生一条诊断记录；正常请求不调用此函数。 */
export function reportApiFailure(failure: ApiFailure, sink: DiagnosticSink = console): void {
  emit(sink, 'warn', {
    time: new Date().toISOString(),
    event: 'api.failed',
    method: failure.method,
    path: diagnosticPath(failure.path),
    status: failure.status,
    request_id: diagnosticRequestId(failure.requestId) ?? null,
    duration_ms: Number.isFinite(failure.durationMs)
      ? Math.max(0, Math.round(failure.durationMs * 10) / 10)
      : 0,
    reason: failure.reason,
  })
}

const errorTypes = new Set([
  'Error',
  'TypeError',
  'RangeError',
  'ReferenceError',
  'SyntaxError',
  'URIError',
  'EvalError',
  'AggregateError',
  'DOMException',
  'ApiError',
])

const lifecyclePhases = new Set([
  'setup function',
  'render function',
  'watcher getter',
  'watcher callback',
  'watcher cleanup',
  'native event handler',
  'component event handler',
  'vnode hook',
  'directive hook',
  'transition hook',
  'ref function',
  'async component loader',
  'scheduler flush',
  'component update',
  'app unmount cleanup function',
  'beforeCreate hook',
  'created hook',
  'beforeMount hook',
  'mounted hook',
  'beforeUpdate hook',
  'updated hook',
  'beforeUnmount hook',
  'unmounted hook',
  'activated hook',
  'deactivated hook',
  'errorCaptured hook',
  'serverPrefetch hook',
  'renderTracked hook',
  'renderTriggered hook',
])

/** Vue生产版本传入文档编号，开发版本传入固定生命周期名称，其他文本不回显。 */
function diagnosticPhase(info: string): string {
  if (lifecyclePhases.has(info)) return info
  const code = info.match(/^https:\/\/vuejs\.org\/error-reference\/#runtime-([a-z\d]{1,3})$/)
  return code ? `vue:${code[1]}` : 'unknown'
}

/**
 * 仅提取文件名、行号和列号，既保留定位点，也移除错误消息、完整URL和本机目录。
 * 不直接截取整行stack：异常message可以包含换行，整行输出仍可能带出表单内容。
 */
function diagnosticFrames(error: Error): string[] {
  if (typeof error.stack !== 'string') return []
  let stack = error.stack
  const heading = error.message ? `${error.name}: ${error.message}` : error.name
  if (stack.startsWith(heading)) {
    // message本身可能跨行，必须去掉完整消息，不能只丢弃stack的第一行。
    stack = stack.slice(heading.length)
  } else if (error.message && stack.includes(error.message)) {
    // 非标准stack无法明确分离消息与帧时，宁可省略帧，也不回显输入内容。
    return []
  }
  const frames: string[] = []
  for (const line of stack.split('\n')) {
    if (!/^\s*at\s/.test(line) && !/^[^\s@]*@(?:https?|file):/.test(line)) continue
    const match = line.match(
      /[\/\\]([a-z\d_.-]{1,100}\.(?:[cm]?[jt]sx?|vue|html))(?:[?#][^)\s]*)?:(\d+):(\d+)\)?$/i,
    )
    if (match) frames.push(`${match[1]}:${match[2]}:${match[3]}`)
    if (frames.length === 12) break
  }
  return frames
}

/** Vue未处理异常只提供类型与安全调用位置，不记录实例、props或异常message。 */
export function reportUiFailure(
  error: unknown,
  info: string,
  sink: DiagnosticSink = console,
): void {
  try {
    const native = error instanceof Error
    emit(sink, 'error', {
      time: new Date().toISOString(),
      event: 'ui.failed',
      error_type: native ? (errorTypes.has(error.name) ? error.name : 'Error') : 'NonError',
      phase: diagnosticPhase(info),
      frames: native ? diagnosticFrames(error) : [],
    })
  } catch {
    // 第三方可能抛出带异常getter的对象，诊断不能再次触发Vue错误处理。
    emit(sink, 'error', { event: 'ui.failed', error_type: 'UnknownError', frames: [] })
  }
}
