export interface ModelSettings {
  base_url: string
  model: string
  api_mode: 'auto' | 'responses' | 'chat_completions'
  has_api_key: boolean
}

export type EmbeddingProvider = 'local' | 'openrouter'
export type RetrievalMode = 'hybrid' | 'bm25'

export interface EmbeddingIndexStatus {
  vector_enabled?: boolean
  mode?: RetrievalMode
  message?: string
  reason?: string
  embedding_provider?: EmbeddingProvider
  embedding_model?: string
  collection_count?: number
}

export interface EmbeddingSettings {
  provider: EmbeddingProvider
  provider_label?: string
  model?: string
  openrouter_url: string
  openrouter_model: string
  has_api_key: boolean
  openrouter_has_api_key?: boolean
  local_model_path: string
  local_device: string
  local_batch_size: number
  local_model_exists?: boolean
  configured?: boolean
  vector_enabled: boolean
  retrieval_mode: RetrievalMode
  index_status?: EmbeddingIndexStatus
  notice?: string
  restart_notice?: string
}

export interface EmbeddingTestResponse {
  ok: boolean
  provider: EmbeddingProvider
  model: string
  dimension?: number | null
  message: string
}


export interface UserPublic {
  user_id: string
  username: string
  email?: string | null
  display_name?: string | null
  created_at?: string | null
}

export interface AuthResponse {
  access_token: string
  token_type: string
  expires_at: string
  user: UserPublic
}

export interface CurrentUserResponse {
  user: UserPublic
}

const ACCESS_TOKEN_KEY = 'yunstack.access_token'
const CURRENT_USER_KEY = 'yunstack.current_user'

function browserStorage(): Storage | null {
  return typeof window !== 'undefined' && window.localStorage ? window.localStorage : null
}

export function getAccessToken(): string {
  return browserStorage()?.getItem(ACCESS_TOKEN_KEY) || ''
}

export function saveAuth(auth: AuthResponse): void {
  const storage = browserStorage()
  if (!storage) return
  storage.setItem(ACCESS_TOKEN_KEY, auth.access_token)
  storage.setItem(CURRENT_USER_KEY, JSON.stringify(auth.user))
}

export function clearAuth(): void {
  const storage = browserStorage()
  if (!storage) return
  storage.removeItem(ACCESS_TOKEN_KEY)
  storage.removeItem(CURRENT_USER_KEY)
}

export function getCachedUser(): UserPublic | null {
  const raw = browserStorage()?.getItem(CURRENT_USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as UserPublic
  } catch {
    browserStorage()?.removeItem(CURRENT_USER_KEY)
    return null
  }
}

function notifyAuthExpired(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('yunstack:auth-expired'))
  }
}

export type QuizType = 'single_choice' | 'true_false' | 'fill_blank' | 'short_answer'

export interface Quiz {
  quiz_id: string
  /** 独立练习记录编号；全局课程练习优先使用它判分和删除。 */
  practice_id?: string | null
  question_type: QuizType
  question: string
  options?: Record<string, string> | null
}

export interface Grade {
  quiz_id: string
  correct: boolean
  correct_answer?: string | null
  explanation?: string | null
  feedback?: string | null
}

export interface ChatMetadata {
  quiz?: Quiz | null
  quizzes?: Quiz[] | null
  grade?: Grade | null
}

export interface AgentStatus {
  stage: string
  state: 'running' | 'completed' | 'failed'
  message: string
  count?: number
  retrieval_mode?: RetrievalMode
  notice?: string
}

export type ChatEvent =
  | { event: 'session'; session_id: string }
  | ({ event: 'status' } & AgentStatus)
  | { event: 'token'; text: string }
  | { event: 'sources'; sources: Record<string, string> }
  | { event: 'grade'; data: Grade }
  | { event: 'metadata'; data: ChatMetadata }
  | { event: 'done' }
  | { event: 'error'; message: string }

async function responseError(response: Response): Promise<Error & { status: number }> {
  let message = `请求失败（${response.status}）`
  try {
    const payload = await response.json()
    const detail = payload?.detail
    message = typeof detail === 'string'
      ? detail
      : Array.isArray(detail)
        ? detail.map((item: { msg?: string }) => item.msg || '').filter(Boolean).join('；') || message
        : message
  } catch { /* Keep the readable fallback. */ }
  return Object.assign(new Error(message), { status: response.status })
}

async function fetchWithAuth(
  path: string,
  options: RequestInit = {},
  authenticated = true,
): Promise<Response> {
  const headers = new Headers(options.headers || {})
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  const token = getAccessToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)

  const response = await fetch(path, { ...options, headers })
  if (authenticated && response.status === 401) {
    clearAuth()
    notifyAuthExpired()
  }
  return response
}

async function request<T>(
  path: string,
  body?: unknown,
  method = 'POST',
  authenticated = true,
): Promise<T> {
  const response = await fetchWithAuth(path, {
    method,
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  }, authenticated)
  if (!response.ok) throw await responseError(response)
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

async function getModelSettings(): Promise<ModelSettings> {
  const response = await fetchWithAuth('/api/settings/model')
  if (!response.ok) throw await responseError(response)
  return response.json() as Promise<ModelSettings>
}

/** POST + SSE parser, because the browser's EventSource API only supports GET. */
async function streamChat(
  message: string,
  sessionId: string | undefined,
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetchWithAuth('/api/chat', {
    signal,
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
    body: JSON.stringify({ message, session_id: sessionId }),
  })
  if (!response.ok) throw await responseError(response)
  if (!response.body) throw new Error('浏览器没有收到流式响应，请重试。')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let completed = false

  const dispatch = (block: string) => {
    if (completed) return
    let eventName = 'message'
    const data: string[] = []
    for (const line of block.split(/\r?\n/)) {
      if (!line || line.startsWith(':')) continue
      if (line.startsWith('event:')) eventName = line.slice(6).trim()
      else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
    }
    if (data.length === 0) return
    let payload: Record<string, unknown>
    try {
      payload = JSON.parse(data.join('\n')) as Record<string, unknown>
    } catch {
      throw new Error('服务器返回了无法识别的流式数据。')
    }

    if (eventName === 'error') throw new Error(String(payload.message || '聊天请求失败，请重试。'))
    if (eventName === 'session') onEvent({ event: 'session', session_id: String(payload.session_id || '') })
    else if (eventName === 'status') {
      const state = payload.state
      if (
        typeof payload.stage !== 'string' ||
        typeof payload.message !== 'string' ||
        (state !== 'running' && state !== 'completed' && state !== 'failed')
      ) {
        throw new Error('服务器返回了无效的运行状态。')
      }
      onEvent({
        event: 'status',
        stage: payload.stage,
        state,
        message: payload.message,
        count: typeof payload.count === 'number' ? payload.count : undefined,
        retrieval_mode: payload.retrieval_mode === 'hybrid' || payload.retrieval_mode === 'bm25'
          ? payload.retrieval_mode
          : undefined,
        notice: typeof payload.notice === 'string' ? payload.notice : undefined,
      })
    }
    else if (eventName === 'token') onEvent({ event: 'token', text: String(payload.text || '') })
    else if (eventName === 'sources') onEvent({ event: 'sources', sources: (payload.sources || {}) as Record<string, string> })
    else if (eventName === 'grade') onEvent({ event: 'grade', data: (payload.data || {}) as Grade })
    else if (eventName === 'metadata') onEvent({ event: 'metadata', data: (payload.data || {}) as ChatMetadata })
    else if (eventName === 'done') { completed = true; onEvent({ event: 'done' }) }
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const blocks = buffer.split(/\r?\n\r?\n/)
      buffer = blocks.pop() || ''
      for (const block of blocks) dispatch(block)
      if (completed) return
      if (done) break
    }
    if (buffer.trim()) dispatch(buffer)
  } finally {
    await reader.cancel().catch(() => { /* The aborted stream may already be closed. */ })
    reader.releaseLock()
  }
  if (!completed) throw new Error('连接提前结束了，请重试。')
}

async function get<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetchWithAuth(path, options)
  if (!response.ok) throw await responseError(response)
  return response.json() as Promise<T>
}

export const api = {
  login: (username_or_email: string, password: string) =>
    request<AuthResponse>('/api/auth/login', { username_or_email, password }, 'POST', false),
  register: (payload: { username: string; email?: string; password: string; display_name?: string }) =>
    request<AuthResponse>('/api/auth/register', payload, 'POST', false),
  getCurrentUser: () => get<CurrentUserResponse>('/api/auth/me'),
  logout: () => request<{ ok: boolean }>('/api/auth/logout'),
  streamChat,
  getSessions: (limit = 30) => get<{ conversations: SessionSummary[] }>(`/api/sessions?limit=${limit}`),
  getPracticeQuizzes: (signal?: AbortSignal) => get<{ quizzes: PracticeQuizItem[] }>('/api/practice/quizzes', { cache: 'no-store', signal }),
  getLatestSession: () => get<RestoredSession>('/api/sessions/latest'),
  getSession: (sessionId: string) => get<RestoredSession>(`/api/sessions/${encodeURIComponent(sessionId)}`),
  getModelSettings,
  saveModelSettings: (settings: ModelSettings & { api_key: string }) =>
    request<{ ok: boolean; has_api_key: boolean }>('/api/settings/model', settings, 'PUT'),
  testModelSettings: () => request<{ ok: boolean; reply: string }>('/api/settings/model/test', {}),
  getEmbeddingSettings: () => get<EmbeddingSettings>('/api/settings/embedding'),
  saveEmbeddingSettings: (settings: EmbeddingSettings & { openrouter_api_key: string }) =>
    request<EmbeddingSettings>('/api/settings/embedding', settings, 'PUT'),
  testEmbeddingSettings: () => request<EmbeddingTestResponse>('/api/settings/embedding/test', {}),
  createQuiz: (topic: string, question_type?: QuizType, count = 1, session_id?: string) =>
    request<Quiz | Quiz[]>('/api/course/quiz', {
      topic, question_type, count,
      ...(session_id ? { session_id } : {}),
    }),
  gradeQuiz: (quiz_id: string, answer: string, session_id?: string, practice_id?: string | null) =>
    request<Grade>('/api/course/quiz/grade', {
      ...(practice_id ? { practice_id } : { quiz_id }),
      answer,
      ...(session_id ? { session_id } : {}),
    }),
  deleteSession: (session_id: string) =>
    request<{ ok: boolean; session_id: string }>(`/api/sessions/${encodeURIComponent(session_id)}`, undefined, 'DELETE'),
  deletePracticeQuiz: (practice_id: string) =>
    request<{ ok: boolean; practice_id: string }>(`/api/practice/quizzes/${encodeURIComponent(practice_id)}`, undefined, 'DELETE'),
  deleteSessionQuiz: (session_id: string, quiz_id: string) =>
    request<{ ok?: boolean }>(`/api/sessions/${encodeURIComponent(session_id)}/quizzes/${encodeURIComponent(quiz_id)}`, undefined, 'DELETE'),
}

export type SessionSummary = {
  session_id: string
  title: string
  preview: string
  updated_at: string
  message_count: number
}

export type RestoredQuiz = {
  quiz_id: string
  practice_id?: string | null
  question_type: QuizType
  question: string
  options?: Record<string, string> | null
}

export type SessionQuizStatus = 'unanswered' | 'answered_correct' | 'answered_wrong'

export type SessionQuizItem = RestoredQuiz & {
  /** 新数据来自独立练习表；旧会话数据可能没有来源会话。 */
  session_id?: string | null
  source_session_id?: string | null
  correct_answer?: string | null
  explanation?: string | null
  status: SessionQuizStatus
  student_answer?: string | null
  correct?: boolean | null
  feedback?: string | null
  /** 已持久化的错题完整讲评；为空表示尚未生成。 */
  full_review?: string | null
  created_at?: string | null
  answered_at?: string | null
}

export type PracticeQuizItem = SessionQuizItem & {
  practice_id: string
  user_id?: string | null
}

export type RestoredSession = {
  session_id: string
  history: Array<{ role: 'user' | 'assistant'; content: string }>
  active_quiz?: RestoredQuiz | null
  quizzes?: SessionQuizItem[]
}






