import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { ArrowDown, ArrowRight, BookOpen, Command, Lightbulb, Send, Sparkles, Square, Target } from 'lucide-react'
import { api, type ChatEvent, type RestoredSession, type SessionQuizItem } from '../lib/api'
import type { ChatLine } from '../lib/chat-state'
import ChatMessage from './ChatMessage'
import { mergeQuizzes, normalizeQuiz, restoreChatLines, sessionQuizzes } from '../lib/quiz-state'

type Conversation = { sessionId: string; lines: ChatLine[]; quizzes: SessionQuizItem[] }
type Props = { selection: { id: string; token: number } | null; newChatToken: number; onSessionIdChanged: (id: string) => void; onSessionsChanged: () => void; onSessionLoadStart: (id: string) => void; onSessionLoadEnd: () => void; onQuizRequested: (sessionId: string, quizzes: SessionQuizItem[], review?: boolean) => void; onQuizPrepared: (sessionId: string, quizzes: SessionQuizItem[]) => void; onQuizIntent: (sessionId: string) => void; onQuizIntentNavigate: (sessionId: string) => void; onQuizIntentFinished: () => void; onQuizzesChanged: (quizzes: SessionQuizItem[]) => void; practiceUpdate: { sessionId: string; quizzes: SessionQuizItem[] } | null }
const welcomeLine: ChatLine = {
  id: 'welcome', role: 'assistant', status: 'done',
  content: '你好，我是你的云栈学习助手。\n\n我可以陪你梳理云计算课程知识、解答课件问题，也可以随时为你生成练习题。今天想从哪里开始？',
}
const starters = [
  { icon: BookOpen, title: '解释一个知识点', text: '请用简单易懂的方式解释 Linux 中的进程和线程有什么区别？', tone: 'blue' },
  { icon: Target, title: '来一道练习题', text: '出一道关于 Nginx 负载均衡的单选题', tone: 'green' },
  { icon: Lightbulb, title: '帮我梳理重点', text: '帮我梳理一下 Linux 用户和权限管理的重点', tone: 'gold' },
]
const slowResponseDelay = 15000

function makeId() {
  return globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export default function ChatPage({ selection, newChatToken, onSessionIdChanged, onSessionsChanged, onSessionLoadStart, onSessionLoadEnd, onQuizRequested, onQuizPrepared, onQuizIntent, onQuizIntentNavigate, onQuizIntentFinished, onQuizzesChanged, practiceUpdate }: Props) {
  const [conversation, setConversation] = useState<Conversation>({ sessionId: '', lines: [welcomeLine], quizzes: [] })
  const { lines } = conversation
  const [input, setInput] = useState('')
  const [restoreLoading, setRestoreLoading] = useState(true)
  const [restoreError, setRestoreError] = useState('')
  const restoreSequence = useRef(0)
  const [busy, setBusy] = useState(false)
  const [slow, setSlow] = useState(false)
  const [showJump, setShowJump] = useState(false)
  const [unread, setUnread] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const followLatest = useRef(true)
  const activeRequest = useRef<AbortController | null>(null)
  const requestSequence = useRef(0)
  const sessionIdRef = useRef('')
  const waitTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  function cancelCurrentRequest() {
    ++requestSequence.current
    const request = activeRequest.current
    activeRequest.current = null
    request?.abort()
    clearTimeout(waitTimer.current)
    setBusy(false)
    setSlow(false)
  }

  function restoredConversation(data: RestoredSession): Conversation {
    const restored = restoreChatLines(data)
    return { sessionId: data.session_id, lines: restored.length ? restored : [welcomeLine], quizzes: sessionQuizzes(data) }
  }

  useEffect(() => {
    // Quiz metadata does not always include its parent session_id. Attach the
    // conversation's session before syncing to the global practice list.
    const sessionQuizzes = conversation.quizzes.map(quiz => ({
      ...quiz, session_id: quiz.session_id || conversation.sessionId || null,
    }))
    onQuizzesChanged(sessionQuizzes)
  }, [conversation.quizzes, conversation.sessionId, onQuizzesChanged])

  useEffect(() => {
    if (!practiceUpdate || practiceUpdate.sessionId !== sessionIdRef.current) return
    setConversation(current => ({ ...current, quizzes: practiceUpdate.quizzes }))
  }, [practiceUpdate])

  useEffect(() => {
    // /chat represents a new conversation. Existing conversations are restored
    // only when the URL contains their session id (/chat/:session_id).
    setRestoreLoading(false)
  }, [])

  useEffect(() => {
    if (newChatToken === 0) return
    // Starting a new chat must invalidate pending restores and stop any old SSE stream.
    ++restoreSequence.current
    cancelCurrentRequest()
    setConversation({ sessionId: '', lines: [welcomeLine], quizzes: [] })
    sessionIdRef.current = ''
    onSessionIdChanged('')
    setInput('')
    setRestoreError('')
    setRestoreLoading(false)
    followLatest.current = true
    setShowJump(false)
    setUnread(false)
    onSessionLoadEnd()
  }, [newChatToken])

  useEffect(() => {
    if (!selection) return
    const controller = new AbortController()
    const sequence = ++restoreSequence.current
    cancelCurrentRequest()
    setRestoreLoading(true)
    setRestoreError('')
    onSessionLoadStart(selection.id)
    void api.getSession(selection.id).then(data => {
      if (!controller.signal.aborted && sequence === restoreSequence.current) {
        setConversation(restoredConversation(data))
        sessionIdRef.current = data.session_id
        onSessionIdChanged(data.session_id)
        setInput('')
      }
    }).catch(error => {
      if (!controller.signal.aborted && sequence === restoreSequence.current) {
        setRestoreError(error instanceof Error ? error.message : '对话加载失败，请重试。')
      }
    }).finally(() => {
      if (!controller.signal.aborted && sequence === restoreSequence.current) {
        setRestoreLoading(false)
        onSessionLoadEnd()
      }
    })
    return () => controller.abort()
  }, [selection?.token])

  useLayoutEffect(() => {
    const box = scrollRef.current
    if (!box || !followLatest.current) return
    box.scrollTop = box.scrollHeight
    setShowJump(false)
    setUnread(false)
  }, [lines])

  useLayoutEffect(() => {
    const box = inputRef.current
    if (!box) return
    box.style.height = 'auto'
    box.style.height = `${Math.min(box.scrollHeight, 130)}px`
  }, [input])

  function updateLine(id: string, update: (line: ChatLine) => ChatLine) {
    setConversation(current => ({ ...current, lines: current.lines.map(line => line.id === id ? update(line) : line) }))
  }

  function upsertQuiz(quiz: SessionQuizItem, targetLineId?: string) {
    setConversation(current => {
      const index = current.quizzes.findIndex(item => item.quiz_id === quiz.quiz_id)
      const quizzes = [...current.quizzes]
      if (index < 0) quizzes.push(quiz)
      else quizzes[index] = { ...quizzes[index], ...quiz }
      const lineId = targetLineId || `quiz-${quiz.quiz_id}`
      const lineIndex = current.lines.findIndex(line => line.id === lineId || line.quizzes?.some(item => item.quiz_id === quiz.quiz_id))
      const nextQuiz = quizzes.find(item => item.quiz_id === quiz.quiz_id) || quiz
      const nextLine: ChatLine = {
        id: lineIndex >= 0 ? current.lines[lineIndex].id : lineId,
        role: 'assistant', content: lineIndex >= 0 ? current.lines[lineIndex].content : '', status: lineIndex >= 0 ? current.lines[lineIndex].status : 'done',
        // Turn the temporary intent card into a persistent generated-practice card.
        quizIntent: true,
        quiz: { ...nextQuiz },
        quizzes: lineIndex >= 0 ? [...(current.lines[lineIndex].quizzes || []).filter(item => item.quiz_id !== nextQuiz.quiz_id), nextQuiz] : [nextQuiz],
        grade: nextQuiz.correct === null || nextQuiz.correct === undefined
          ? lineIndex >= 0 ? current.lines[lineIndex].grade : null
          : { quiz_id: nextQuiz.quiz_id, correct: nextQuiz.correct, feedback: nextQuiz.feedback },
      }
      const lines = lineIndex >= 0
        ? current.lines.map((line, itemIndex) => itemIndex === lineIndex ? { ...line, ...nextLine } : line)
        : [...current.lines, nextLine]
      return { ...current, quizzes, lines }
    })
  }

  function updateQuiz(quizId: string, patch: Partial<SessionQuizItem>) {
    setConversation(current => {
      const quizzes = current.quizzes.map(quiz => quiz.quiz_id === quizId ? mergeQuizzes([quiz], [{ ...quiz, ...patch }])[0] : quiz)
      const nextQuiz = quizzes.find(quiz => quiz.quiz_id === quizId)
      if (!nextQuiz) return current
      return {
        ...current,
        quizzes,
        lines: current.lines.map(line => line.quizzes?.some(quiz => quiz.quiz_id === quizId)
          ? { ...line, quiz: { ...nextQuiz }, quizzes: line.quizzes.map(quiz => quiz.quiz_id === quizId ? nextQuiz : quiz) }
          : line),
      }
    })
  }

  function onScroll() {
    const box = scrollRef.current
    if (!box) return
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60
    followLatest.current = atBottom
    setShowJump(!atBottom)
    if (atBottom) setUnread(false)
  }

  function jumpToLatest() {
    const box = scrollRef.current
    if (!box) return
    followLatest.current = true
    box.scrollTop = box.scrollHeight
    setShowJump(false)
    setUnread(false)
  }

  async function sendMessage(raw: string, retry?: { assistantId: string }) {
    const text = raw.trim()
    // A synchronous ref also prevents double submits before React re-renders.
    if (!text || activeRequest.current || restoreLoading) return
    const controller = new AbortController()
    const requestId = ++requestSequence.current
    activeRequest.current = controller
    if (!retry) setInput('')
    followLatest.current = true
    setShowJump(false)
    setUnread(false)
    setBusy(true)
    setSlow(false)
    const initialQuizIds = new Set(conversation.quizzes.map(quiz => quiz.quiz_id))
    let routedQuizzes = false
    let quizIntentRouted = false
    let gradedQuizId = ''
    let streamedContent = ''
    const assistantId = retry?.assistantId || makeId()
    if (retry) {
      updateLine(assistantId, line => ({ ...line, content: '', sources: undefined, quiz: null,
        quizzes: [], practiceQuizIds: undefined, practiceLabel: undefined, grade: null, error: undefined, status: 'streaming', progress: [] }))
    } else {
      const userId = makeId()
      setConversation(current => ({ ...current, lines: [...current.lines,
        { id: userId, role: 'user', content: text, status: 'done' },
        { id: assistantId, role: 'assistant', content: '', status: 'streaming', retryMessage: text, progress: [] },
      ] }))
    }

    function resetWaitTimer() {
      clearTimeout(waitTimer.current)
      setSlow(false)
      waitTimer.current = setTimeout(() => {
        if (activeRequest.current === controller && !controller.signal.aborted) setSlow(true)
      }, slowResponseDelay)
    }
    resetWaitTimer()
    try {
      await api.streamChat(text, sessionIdRef.current || undefined, (event: ChatEvent) => {
        if (activeRequest.current !== controller || controller.signal.aborted) return
        resetWaitTimer()
        if (event.event === 'session') {
          sessionIdRef.current = event.session_id
          setConversation(current => ({ ...current, sessionId: event.session_id }))
          onSessionIdChanged(event.session_id)
        } else if (event.event === 'status') {
          if (!quizIntentRouted && event.stage === 'intent' && event.state === 'completed' && /出题|出一道|来一道|来一题|练习题|习题|测验|考我|quiz/i.test(text) && !/不要|不需要|别给我|停止出题/.test(text)) {
            quizIntentRouted = true
            updateLine(assistantId, line => ({ ...line, quizIntent: true }))
            onQuizIntent(sessionIdRef.current)
          }
          updateLine(assistantId, line => {
            const progress = [...(line.progress || [])]
            const index = progress.findIndex(step => step.stage === event.stage)
            const next = {
              stage: event.stage,
              state: event.state,
              message: event.message,
              count: event.count,
              retrieval_mode: event.retrieval_mode,
              notice: event.notice,
            }
            if (index < 0) progress.push(next)
            else progress[index] = next
            return { ...line, progress }
          })
        } else if (event.event === 'token') {
          streamedContent += event.text
          if (gradedQuizId) updateQuiz(gradedQuizId, { feedback: streamedContent })
          if (!followLatest.current && event.text) setUnread(true)
          updateLine(assistantId, line => ({ ...line, content: line.content + event.text }))
        } else if (event.event === 'sources') {
          updateLine(assistantId, line => ({ ...line, sources: event.sources }))
        } else if (event.event === 'grade') {
          if (!followLatest.current) setUnread(true)
          gradedQuizId = event.data.quiz_id
          updateLine(assistantId, line => ({ ...line, grade: event.data, practiceQuizIds: [event.data.quiz_id], practiceLabel: 'review' }))
          updateQuiz(event.data.quiz_id, {
            status: event.data.correct ? 'answered_correct' : 'answered_wrong',
            correct: event.data.correct,
            student_answer: text, correct_answer: event.data.correct_answer, explanation: event.data.explanation,
            feedback: streamedContent || event.data.feedback || event.data.explanation || null,
          })
        } else if (event.event === 'metadata') {
          if (!followLatest.current) setUnread(true)
          updateLine(assistantId, line => ({ ...line, quiz: event.data.quiz ?? line.quiz, grade: event.data.grade ?? line.grade }))
          const metadataQuizzes = [
            ...(event.data.quiz ? [event.data.quiz] : []),
            ...(event.data.quizzes || []),
          ]
          const normalizedQuizzes = [...new Map(metadataQuizzes.map(quiz => [quiz.quiz_id, normalizeQuiz(quiz)])).values()]
          normalizedQuizzes.forEach(quiz => upsertQuiz(quiz, assistantId))
          if (normalizedQuizzes.length > 0) {
            updateLine(assistantId, line => ({ ...line, practiceQuizIds: normalizedQuizzes.map(quiz => quiz.quiz_id), practiceLabel: 'questions' }))
            if (!routedQuizzes) {
              if (quizIntentRouted) onQuizPrepared(sessionIdRef.current, normalizedQuizzes)
              else onQuizRequested(sessionIdRef.current, normalizedQuizzes)
            }
            routedQuizzes = true
          }
          if (event.data.grade) {
            gradedQuizId = event.data.grade.quiz_id
            updateLine(assistantId, line => ({ ...line, practiceQuizIds: [event.data.grade!.quiz_id], practiceLabel: 'review' }))
            updateQuiz(event.data.grade.quiz_id, {
              status: event.data.grade.correct ? 'answered_correct' : 'answered_wrong',
              correct: event.data.grade.correct,
              student_answer: text, correct_answer: event.data.grade.correct_answer, explanation: event.data.grade.explanation,
              feedback: streamedContent || event.data.grade.feedback || event.data.grade.explanation || null,
            })
          }
        } else if (event.event === 'error') {
          throw new Error(event.message)
        }
      }, controller.signal)
      if (activeRequest.current === controller) {
        if (quizIntentRouted && !routedQuizzes) onQuizIntentFinished()
        updateLine(assistantId, line => ({ ...line, status: 'done', error: undefined }))
        onSessionsChanged()
        // Reconcile using the existing session API if a stream supplied no quiz metadata.
        // Never route by guessing the user's intent or parsing Markdown as a question.
        if (!routedQuizzes && sessionIdRef.current) {
          const completedSessionId = sessionIdRef.current
          void api.getSession(completedSessionId).then(snapshot => {
            if (requestId !== requestSequence.current || controller.signal.aborted || sessionIdRef.current !== completedSessionId) return
            const restored = sessionQuizzes(snapshot)
            const generated = restored.filter(quiz => !initialQuizIds.has(quiz.quiz_id))
            restored.forEach(quiz => {
              if (generated.some(item => item.quiz_id === quiz.quiz_id)) upsertQuiz(quiz, assistantId)
              else if (quiz.quiz_id !== gradedQuizId) updateQuiz(quiz.quiz_id, quiz)
            })
            if (generated.length) {
              updateLine(assistantId, line => ({ ...line, practiceQuizIds: generated.map(quiz => quiz.quiz_id), practiceLabel: 'questions' }))
              if (quizIntentRouted) onQuizPrepared(completedSessionId, generated)
              else onQuizRequested(completedSessionId, generated)
            }
          }).catch(() => { /* A reconciliation failure must not block ordinary chatting. */ })
        }
      }
    } catch (error) {
      if (activeRequest.current === controller) {
        if (quizIntentRouted) onQuizIntentFinished()
        updateLine(assistantId, line => ({ ...line,
          status: controller.signal.aborted ? 'stopped' : 'error',
          error: controller.signal.aborted ? undefined : error instanceof Error ? error.message : '连接失败，请重试。',
        }))
      }
    } finally {
      if (activeRequest.current === controller) {
        activeRequest.current = null
        clearTimeout(waitTimer.current)
        setBusy(false)
        setSlow(false)
      }
    }
  }

  async function openPractice(line: ChatLine, quizIds: string[], review: boolean) {
    const sessionId = sessionIdRef.current
    if (line.quizIntent && quizIds.length === 0) {
      onQuizIntentNavigate(sessionId)
      return
    }
    const sequence = requestSequence.current
    let available = mergeQuizzes((line.quizzes || (line.quiz ? [line.quiz] : [])).map(normalizeQuiz), conversation.quizzes)
    if (quizIds.some(id => !available.some(quiz => quiz.quiz_id === id)) && sessionId) {
      try {
        available = mergeQuizzes(available, sessionQuizzes(await api.getSession(sessionId)))
      } catch {
        if (sessionIdRef.current === sessionId && requestSequence.current === sequence) setRestoreError('练习记录读取失败，请重试。')
        return
      }
    }
    if (sessionIdRef.current !== sessionId || requestSequence.current !== sequence) return
    const selected = quizIds.flatMap(id => {
      const quiz = available.find(item => item.quiz_id === id)
      if (!quiz) return []
      const grade = line.grade?.quiz_id === id ? line.grade : undefined
      return [{ ...quiz, ...(grade ? { correct: grade.correct, status: grade.correct ? 'answered_correct' as const : 'answered_wrong' as const,
        correct_answer: grade.correct_answer || quiz.correct_answer, explanation: grade.explanation || quiz.explanation } : {}),
        feedback: review && line.content.trim() ? line.content : quiz.feedback }]
    })
    if (!selected.length) { setRestoreError('暂未找到这道题的练习记录，请重新选择会话。'); return }
    setRestoreError('')
    onQuizRequested(sessionId, selected, review)
  }

  function stopGeneration() {
    activeRequest.current?.abort()
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void sendMessage(input)
  }

  function onInputKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      if (!busy) void sendMessage(input)
    }
  }

  const hasConversation = lines.some(line => line.role === 'user')
  const latestAssistantId = [...lines].reverse().find(line => line.role === 'assistant')?.id

  return <section className="chat-view" aria-label="学习助手对话">
    <div className="chat-scroll" ref={scrollRef} onScroll={onScroll}>
      {(restoreLoading || restoreError) && <div className={`restore-notice ${restoreError ? 'is-error' : ''}`} role="status">{restoreError || '正在恢复对话…'}</div>}
      <div className={`chat-inner ${hasConversation ? 'has-conversation' : ''}`}>
        {!hasConversation ? <>
          <div className="welcome-kicker"><span className="sparkle"><Sparkles size={14} /></span>你的专属云计算学习伙伴</div>
          <h1>把难点交给我，<em>把进步留给你。</em></h1>
          <p className="welcome-sub">从一个问题开始，让每一次好奇都有回应。</p>
        </> : <div className="conversation-caption"><span className="sparkle"><Sparkles size={13} /></span>正在陪你学习</div>}
        <div className="conversation" role="log" aria-live={busy ? 'off' : 'polite'} aria-relevant="additions text" aria-label="聊天记录">
          {lines.map(line => <ChatMessage key={line.id} line={line} busy={busy}
            slow={slow && line.status === 'streaming'} onSend={text => void sendMessage(text)}
            onOpenPractice={(quizIds, review) => void openPractice(line, quizIds, review)}
            onOpenPracticeIntent={() => void openPractice(line, [], false)}
            onRetry={line.retryMessage && line.id === latestAssistantId
              ? () => void sendMessage(line.retryMessage!, { assistantId: line.id }) : undefined} />)}
        </div>
        {!hasConversation && <div className="starter-grid">{starters.map(({ icon: Icon, title, text, tone }) =>
          <button className="starter-card" key={title} onClick={() => void sendMessage(text)}>
            <span className={`starter-icon ${tone}`}><Icon size={17} /></span><span className="starter-title">{title}</span>
            <span className="starter-text">{text}</span><ArrowRight className="starter-arrow" size={16} />
          </button>)}</div>}
        <div className="scroll-tail" />
      </div>
    </div>
    <div className="composer-wrap">
      <div className="jump-latest-rail">{showJump && <button className="jump-latest" type="button" onClick={jumpToLatest}>
        <ArrowDown size={14} />{unread ? '有新回复' : '回到底部'}
      </button>}</div>
      <form className="composer" onSubmit={submit}>
        <textarea ref={inputRef} value={input} onChange={event => setInput(event.target.value)} onKeyDown={onInputKeyDown}
          aria-label="消息输入框" placeholder={busy ? '可以先写下一个问题，当前回复完成后再发送…' : '问我任何关于云计算的问题…'} rows={1} maxLength={2000} />
        <div className="composer-bottom"><span><Command size={13} /> Enter 发送 <span className="key-divider">·</span> Shift + Enter 换行</span>
          {busy ? <button key="stop" className="send-button stop-button" type="button" onClick={event => { event.preventDefault(); stopGeneration() }} aria-label="停止生成" title="停止生成"><Square size={13} fill="currentColor" /></button>
            : <button key="send" className="send-button" type="submit" disabled={!input.trim() || restoreLoading} aria-label="发送消息"><Send size={16} /></button>}
        </div>
      </form>
      <div className="disclaimer">云栈助手可能会有疏漏，重要内容请结合课程资料核对。</div>
    </div>
  </section>
}
