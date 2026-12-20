import { useCallback, useEffect, useState } from 'react'
import { CircleHelp, Menu, Settings2, Sparkles, X } from 'lucide-react'
import ConfirmDialog from './components/ConfirmDialog'
import ChatPage from './components/ChatPage'
import PracticePage from './components/PracticePage'
import Sidebar from './components/Sidebar'
import { mergeQuizzes } from './lib/quiz-state'
import ModelSettingsModal from './components/ModelSettingsModal'
import AuthPage from './components/AuthPage'
import { api, clearAuth, getAccessToken, saveAuth, type AuthResponse, type SessionQuizItem, type SessionSummary, type UserPublic } from './lib/api'

type View = 'chat' | 'practice'
type SessionSelection = { id: string; token: number }
type AppRoute = { view: View; sessionId: string }

function parseRoute(pathname: string): AppRoute {
  const segments = pathname.split('/').filter(Boolean).map(segment => {
    try { return decodeURIComponent(segment) } catch { return segment }
  })
  if (segments[0] === 'practice') return { view: 'practice', sessionId: '' }
  if (segments[0] === 'chat') return { view: 'chat', sessionId: segments[1] || '' }
  return { view: 'chat', sessionId: '' }
}

function chatPath(sessionId: string) {
  return sessionId ? `/chat/${encodeURIComponent(sessionId)}` : '/chat'
}

function WorkspaceApp({ user, onLogout }: { user: UserPublic; onLogout: () => void }) {
  const [route, setRoute] = useState<AppRoute>(() => parseRoute(window.location.pathname))
  const view = route.view
  const [mobileNav, setMobileNav] = useState(false)
  const [newChatToken, setNewChatToken] = useState(0)
  const [selection, setSelection] = useState<SessionSelection | null>(() => route.sessionId ? { id: route.sessionId, token: 0 } : null)
  const [currentSessionId, setCurrentSessionId] = useState(route.sessionId)
  const [practiceEntryQuizzes, setPracticeEntryQuizzes] = useState<SessionQuizItem[]>([])
  const [practiceUpdate, setPracticeUpdate] = useState<{ sessionId: string; quizzes: SessionQuizItem[] } | null>(null)
  const [practiceFocus, setPracticeFocus] = useState({ id: '', token: 0, review: false })
  const [practiceGenerating, setPracticeGenerating] = useState(false)
  const [sessions, setSessions] = useState<SessionSummary[]>([])
  const [sessionsLoading, setSessionsLoading] = useState(true)
  const [sessionsError, setSessionsError] = useState('')
  const [sessionLoadingId, setSessionLoadingId] = useState('')
  const [toast, setToast] = useState('')
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [sessionToDelete, setSessionToDelete] = useState<SessionSummary | null>(null)
  const [deletingSession, setDeletingSession] = useState(false)

  const refreshSessions = useCallback(async () => {
    try {
      const result = await api.getSessions(30)
      setSessions(result.conversations || [])
      setSessionsError('')
    } catch (error) {
      setSessionsError(error instanceof Error ? error.message : '对话列表加载失败。')
    } finally { setSessionsLoading(false) }
  }, [])

  useEffect(() => { void refreshSessions() }, [refreshSessions])

  function navigate(path: string, replace = false) {
    if (window.location.pathname !== path) {
      if (replace) window.history.replaceState({}, '', path)
      else window.history.pushState({}, '', path)
    }
    setRoute(parseRoute(path))
  }

  useEffect(() => {
    if (window.location.pathname === '/') {
      window.history.replaceState({}, '', '/chat')
      setRoute({ view: 'chat', sessionId: '' })
    }
    function handlePopState() {
      const next = parseRoute(window.location.pathname)
      setRoute(next)
      setMobileNav(false)
      if (next.view === 'chat' && next.sessionId) {
        setCurrentSessionId(next.sessionId)
        setPracticeEntryQuizzes([])
        setSelection({ id: next.sessionId, token: Date.now() })
      } else if (next.view === 'chat') {
        setCurrentSessionId('')
        setPracticeEntryQuizzes([])
        setSelection(null)
        setNewChatToken(token => token + 1)
      }
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  function handleSessionIdChanged(sessionId: string) {
    setCurrentSessionId(sessionId)
    if (route.view === 'chat') navigate(chatPath(sessionId), true)
  }

  async function deleteSession() {
    if (!sessionToDelete || deletingSession) return
    const target = sessionToDelete
    setDeletingSession(true)
    try {
      await api.deleteSession(target.session_id)
      setSessions(current => current.filter(session => session.session_id !== target.session_id))
      setSessionToDelete(null)
      if (currentSessionId === target.session_id) newChat()
      setToast('对话已删除')
      void refreshSessions()
    } catch (error) {
      setToast(error instanceof Error ? error.message : '删除对话失败，请重试。')
    } finally { setDeletingSession(false) }
  }

  function newChat() {
    setSelection(null)
    setSessionLoadingId('')
    setCurrentSessionId('')
    setPracticeEntryQuizzes([])
    setPracticeFocus({ id: '', token: 0, review: false })
    setPracticeGenerating(false)
    setNewChatToken(token => token + 1)
    navigate('/chat')
    setMobileNav(false)
  }

  function handleViewChange(nextView: View) {
    navigate(nextView === 'practice' ? '/practice' : chatPath(currentSessionId))
  }

  const handleChatQuizzesChanged = useCallback((quizzes: SessionQuizItem[]) => {
    setPracticeEntryQuizzes(current => mergeQuizzes(current, quizzes))
  }, [])

  function handleQuizIntent(sessionId: string) {
    if (sessionId) setCurrentSessionId(sessionId)
    setPracticeEntryQuizzes([])
    setPracticeFocus(current => ({ id: '', token: current.token + 1, review: false }))
    setPracticeGenerating(true)
  }

  function handleQuizPrepared(sessionId: string, quizzes: SessionQuizItem[]) {
    if (sessionId) setCurrentSessionId(sessionId)
    // Agent metadata may omit session_id on individual quiz records. The practice
    // view filters its live list by the active session, so attach the known session
    // here just as we do for explicitly requested practice questions.
    const sourcedQuizzes = quizzes.map(quiz => ({ ...quiz, session_id: quiz.session_id || sessionId || null }))
    setPracticeEntryQuizzes(current => mergeQuizzes(current, sourcedQuizzes))
    setPracticeGenerating(false)
  }

  function handleQuizIntentNavigate(sessionId: string) {
    if (sessionId) setCurrentSessionId(sessionId)
    navigate('/practice')
    setMobileNav(false)
  }

  function handleQuizRequested(sessionId: string, quizzes: SessionQuizItem[], review?: boolean) {
    setPracticeGenerating(false)
    if (sessionId) setCurrentSessionId(sessionId)
    const sourcedQuizzes = quizzes.map(quiz => ({ ...quiz, session_id: quiz.session_id || sessionId || null }))
    setPracticeEntryQuizzes(current => mergeQuizzes(current, sourcedQuizzes))
    setPracticeFocus(current => ({ id: quizzes[0]?.quiz_id || '', token: current.token + 1, review: review ?? Boolean(quizzes[0] && quizzes[0].status !== 'unanswered') }))
    navigate('/practice')
    setMobileNav(false)
  }

  function selectSession(sessionId: string) {
    setPracticeEntryQuizzes([])
    setSessionLoadingId(sessionId)
    setCurrentSessionId(sessionId)
    setSelection({ id: sessionId, token: Date.now() })
    navigate(chatPath(sessionId))
    setMobileNav(false)
  }

  return <div className="app-shell">
    <Sidebar view={view} mobileOpen={mobileNav} onChangeView={handleViewChange} onNewChat={newChat} onClose={() => setMobileNav(false)}
      sessions={sessions} sessionsLoading={sessionsLoading} sessionsError={sessionsError} loadingSessionId={sessionLoadingId}
      onSelectSession={selectSession} onDeleteSession={setSessionToDelete} user={user} onLogout={onLogout} />
    <main className="main-area">
      <header className="topbar">
        <button className="mobile-menu icon-button" onClick={() => setMobileNav(true)} aria-label="打开导航"><Menu size={20} /></button>
        <div className="breadcrumb"><span>云栈</span><span className="crumb-sep">/</span><strong>{view === 'chat' ? '学习助手' : '课程练习'}</strong></div>
        <div className="topbar-right"><span className="status-pill"><Sparkles size={13} />课程学习助手</span><span className="topbar-divider" /><button className="help-button" onClick={() => setSettingsOpen(true)}><Settings2 size={17} /><span>模型设置</span></button><button className="help-button" onClick={() => setToast('直接提问课程知识，或在「课程练习」中生成题目。')}><CircleHelp size={17} /><span>使用帮助</span></button></div>
      </header>
      <div className={view === 'chat' ? 'view-panel' : 'view-panel view-panel-hidden'} aria-hidden={view !== 'chat'}>
        <ChatPage selection={selection} newChatToken={newChatToken} onSessionIdChanged={handleSessionIdChanged} onSessionsChanged={() => void refreshSessions()}
          onSessionLoadStart={setSessionLoadingId} onSessionLoadEnd={() => setSessionLoadingId('')} onQuizRequested={handleQuizRequested} onQuizPrepared={handleQuizPrepared} onQuizIntent={handleQuizIntent} onQuizIntentNavigate={handleQuizIntentNavigate} onQuizIntentFinished={() => setPracticeGenerating(false)} onQuizzesChanged={handleChatQuizzesChanged} practiceUpdate={practiceUpdate} />
      </div>
      <div className={view === 'practice' ? 'view-panel' : 'view-panel view-panel-hidden'} aria-hidden={view !== 'practice'}>
        <PracticePage active={view === 'practice'} sessionId={currentSessionId} entryQuizzes={practiceEntryQuizzes} focus={practiceFocus} agentGenerating={practiceGenerating}
          onQuizzesUpdated={quizzes => {
            const currentSessionQuizzes = quizzes.filter(quiz => (quiz.session_id || quiz.source_session_id) === currentSessionId)
            setPracticeEntryQuizzes(currentSessionQuizzes)
            if (currentSessionId) setPracticeUpdate({ sessionId: currentSessionId, quizzes: currentSessionQuizzes })
          }}
          onSessionsChanged={() => void refreshSessions()} />
      </div>
    </main>
    {settingsOpen && <ModelSettingsModal onClose={() => setSettingsOpen(false)} />}
    <ConfirmDialog open={Boolean(sessionToDelete)} title="删除这条对话？" message={`“${sessionToDelete?.title || '新对话'}”及其聊天记录和练习记录将从历史列表中移除，无法撤销。`} busy={deletingSession} onConfirm={() => void deleteSession()} onCancel={() => setSessionToDelete(null)} />
    {toast && <div className="toast"><Sparkles size={16} />{toast}<button onClick={() => setToast('')}><X size={14} /></button></div>}
  </div>
}


export default function App() {
  const [authState, setAuthState] = useState<'checking' | 'signed_out' | 'signed_in'>('checking')
  const [user, setUser] = useState<UserPublic | null>(null)

  useEffect(() => {
    function handleAuthExpired() {
      setUser(null)
      setAuthState('signed_out')
    }
    window.addEventListener('yunstack:auth-expired', handleAuthExpired)
    return () => window.removeEventListener('yunstack:auth-expired', handleAuthExpired)
  }, [])

  useEffect(() => {
    if (!getAccessToken()) {
      setAuthState('signed_out')
      return
    }
    let active = true
    void api.getCurrentUser().then(result => {
      if (!active) return
      setUser(result.user)
      setAuthState('signed_in')
    }).catch(() => {
      if (!active) return
      clearAuth()
      setUser(null)
      setAuthState('signed_out')
    })
    return () => { active = false }
  }, [])

  function handleAuthenticated(auth: AuthResponse) {
    saveAuth(auth)
    setUser(auth.user)
    setAuthState('signed_in')
  }

  async function handleLogout() {
    try {
      if (getAccessToken()) await api.logout()
    } catch {
      // 即使服务端退出请求失败，也清理本地凭证，避免继续使用旧身份。
    } finally {
      clearAuth()
      setUser(null)
      setAuthState('signed_out')
    }
  }

  if (authState === 'checking') {
    return <main className="auth-page auth-loading"><div className="auth-loading-card"><span className="auth-brand-mark small"><span>云</span></span><span>正在验证登录状态…</span></div></main>
  }
  if (authState === 'signed_out' || !user) return <AuthPage onAuthenticated={handleAuthenticated} />
  return <WorkspaceApp key={user.user_id} user={user} onLogout={() => void handleLogout()} />
}
