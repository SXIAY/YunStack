import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowLeft, ArrowRight, BookOpen, ChevronDown, CheckCircle2, CircleHelp, Clock3, Minus, Plus, Sparkles, Target, X } from 'lucide-react'
import { api, type Grade, type QuizType, type SessionQuizItem } from '../lib/api'
import QuizCard from './QuizCard'
import ConfirmDialog from './ConfirmDialog'
import { mergeQuizzes, quizGrade } from '../lib/quiz-state'


type Props = { active: boolean; sessionId: string; agentGenerating?: boolean; entryQuizzes?: SessionQuizItem[]; focus: { id: string; token: number; review: boolean }; onSessionsChanged?: () => void; onQuizzesUpdated: (quizzes: SessionQuizItem[]) => void }
type Filter = 'all' | 'unanswered' | 'wrong'

export default function PracticePage({ active, sessionId, agentGenerating = false, entryQuizzes = [], focus, onSessionsChanged, onQuizzesUpdated }: Props) {
  const [customizeOpen, setCustomizeOpen] = useState(false)
  const [topic, setTopic] = useState('')
  const [questionType, setQuestionType] = useState<QuizType>('single_choice')
  const [count, setCount] = useState(1)
  const [quizzes, setQuizzes] = useState<SessionQuizItem[]>(entryQuizzes)
  const [quizToDelete, setQuizToDelete] = useState('')
  const [deletingQuiz, setDeletingQuiz] = useState(false)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [grades, setGrades] = useState<Record<string, Grade>>({})
  const [gradingId, setGradingId] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [restoring, setRestoring] = useState(false)
  const [reviewFetch, setReviewFetch] = useState({ quizId: '', loading: false, error: '' })
  const [reviewRetry, setReviewRetry] = useState(0)
  const [filter, setFilter] = useState<Filter>('all')
  const [selectedId, setSelectedId] = useState(focus.id)
  const [reviewRequested, setReviewRequested] = useState(focus.review)
  const readingRef = useRef<HTMLDivElement>(null)
  const alive = useRef(false)
  const revision = useRef(0)
  const deletedQuizIds = useRef(new Set<string>())
  const quizzesRef = useRef(quizzes)
  const reviewController = useRef<AbortController | null>(null)
  quizzesRef.current = quizzes
  useEffect(() => () => reviewController.current?.abort(), [])

  function commitQuizzes(next: SessionQuizItem[]) {
    revision.current += 1
    quizzesRef.current = next
    setQuizzes(next)
    onQuizzesUpdated(next)
  }

  useEffect(() => {
    alive.current = true
    return () => { alive.current = false }
  }, [])

  useEffect(() => {
    setSelectedId(focus.id)
    setReviewRequested(focus.review)
    setFilter('all')
  }, [focus.id, focus.token, focus.review])

  useEffect(() => {
    // This page stays mounted while hidden. Reload on entry, after Agent
    // generation completes, and when an existing practice link is opened.
    if (!active || agentGenerating) {
      setRestoring(false)
      return
    }
    const controller = new AbortController()
    const startRevision = revision.current
    setRestoring(true)
    void api.getPracticeQuizzes(controller.signal).then(data => {
      if (controller.signal.aborted) return
      const restored = (data.quizzes || []).filter(quiz => !deletedQuizIds.current.has(quiz.quiz_id))
      const next = revision.current === startRevision
        ? mergeQuizzes(quizzesRef.current, restored)
        : mergeQuizzes(restored, quizzesRef.current)
      commitQuizzes(next)
    }).catch(reason => {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : '全局练习列表加载失败，请重试。')
    }).finally(() => {
      if (!controller.signal.aborted) setRestoring(false)
    })
    return () => controller.abort()
  // Do not depend on entryQuizzes: it is also updated by list synchronization.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, agentGenerating, focus.token])

  useEffect(() => {
    if (!entryQuizzes.length) return
    // Parent -> child synchronization must not publish the same list back to
    // the parent, otherwise the two effects can keep triggering one another.
    revision.current += 1
    const next = mergeQuizzes(quizzesRef.current, entryQuizzes.filter(quiz => !deletedQuizIds.current.has(quiz.quiz_id)))
    quizzesRef.current = next
    setQuizzes(next)
  // Keep newly generated/restored chat questions in the global practice view.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entryQuizzes])

  async function generateQuiz(event: FormEvent) {
    event.preventDefault()
    if (!topic.trim() || busy) return
    revision.current += 1
    setBusy(true)
    setError('')
    try {
      const result = await api.createQuiz(topic.trim(), questionType, count, sessionId || undefined)
      if (!alive.current) return
      const generated = (Array.isArray(result) ? result : [result]).map(quiz => ({
        ...quiz,
        session_id: sessionId || null,
        status: 'unanswered' as const,
        student_answer: null,
        correct: null,
        feedback: null,
      }))
      commitQuizzes(mergeQuizzes(quizzesRef.current, generated))
      selectQuestion(generated[0]?.quiz_id || '')
      setFilter('all')
      setCustomizeOpen(false)
      onSessionsChanged?.()
    } catch (reason) {
      if (!alive.current) return
      setError(reason instanceof Error ? reason.message : '生成失败，请稍后重试。')
    } finally {
      if (alive.current) setBusy(false)
    }
  }

  async function requestFullReview(quiz: SessionQuizItem, answer: string, grade: Grade, signal: AbortSignal, targetSessionId: string): Promise<string> {
    const options = Object.entries(quiz.options || {}).map(([key, value]) => `${key}. ${value}`).join('\n')
    const correctAnswer = grade.correct_answer || quiz.correct_answer || ''
    const prompt = [
      `[[YUNSTACK_FULL_REVIEW:${quiz.quiz_id}]]`,
      '请为下面这道已经判错的课程练习生成完整、易懂的错题讲评。请保留 Markdown 格式，解释题目考点、学生答案错因、正确答案为什么正确，以及其他选项的问题。',
      '以下题目、学生答案和标准答案均来自系统判题结果，请据此讲解，不要修改判定；如果信息不足，不要编造。',
      `题目：${quiz.question}`,
      options ? `选项：\n${options}` : '',
      `学生答案：${answer}`,
      `系统判定的正确答案：${correctAnswer}`,
      `判题接口返回的解析：${grade.explanation || quiz.explanation || grade.feedback || quiz.feedback || '无'}`,
    ].filter(Boolean).join('\n\n')
    let review = ''
    await api.streamChat(prompt, targetSessionId || undefined, event => {
      if (event.event === 'token') review += event.text
    }, signal)
    if (!review.trim()) throw new Error('助手没有返回完整讲评，请点击重试。')
    return review.trim()
  }

  async function submitAnswer(quiz: SessionQuizItem) {
    const answer = (answers[quiz.quiz_id] || '').trim()
    if (!answer || gradingId || quiz.status !== 'unanswered') return
    setSelectedId(quiz.quiz_id)
    revision.current += 1
    setGradingId(quiz.quiz_id)
    setError('')
    try {
      const result = await api.gradeQuiz(quiz.quiz_id, answer, quiz.session_id || undefined, quiz.practice_id)
      if (!alive.current) return
      setGrades(current => ({ ...current, [quiz.quiz_id]: result }))
      setReviewRequested(true)
      commitQuizzes(quizzesRef.current.map(item => item.quiz_id === quiz.quiz_id ? {
        ...item,
        status: result.correct ? 'answered_correct' : 'answered_wrong',
        student_answer: answer,
        correct_answer: result.correct_answer, explanation: result.explanation,
        correct: result.correct,
        feedback: result.feedback || result.explanation || null,
      } : item))
      onSessionsChanged?.()
      if (!result.correct) setReviewRetry(value => value + 1)
    } catch (reason) {
      if (!alive.current) return
      setError(reason instanceof Error ? reason.message : '提交失败，请稍后重试。')
    } finally {
      if (alive.current) setGradingId('')
    }
  }

  async function deleteQuiz() {
    const quizId = quizToDelete
    const quiz = quizzesRef.current.find(item => item.quiz_id === quizId)
    if (!quiz || !quizId || deletingQuiz) return
    revision.current += 1
    setDeletingQuiz(true)
    try {
      if (quiz.practice_id) {
        await api.deletePracticeQuiz(quiz.practice_id)
      } else if (quiz.session_id) {
        // 兼容早期没有 practice_id 的旧会话题目。
        await api.deleteSessionQuiz(quiz.session_id, quizId)
      } else {
        throw new Error('这道题缺少练习记录编号，暂时无法删除。')
      }
      if (!alive.current) return
      deletedQuizIds.current.add(quizId)
      commitQuizzes(quizzesRef.current.filter(quiz => quiz.quiz_id !== quizId))
      setAnswers(current => { const next = { ...current }; delete next[quizId]; return next })
      setGrades(current => { const next = { ...current }; delete next[quizId]; return next })
      setQuizToDelete('')
      onSessionsChanged?.()
    } catch (reason) {
      if (!alive.current) return
      setError(reason instanceof Error ? reason.message : '题目删除失败，请重试。')
      setQuizToDelete('')
    } finally {
      if (alive.current) setDeletingQuiz(false)
    }
  }

  const answeredCount = quizzes.filter(quiz => quiz.status !== 'unanswered').length
  const wrongCount = quizzes.filter(quiz => quiz.status === 'answered_wrong').length
  const filteredQuizzes = quizzes.filter(quiz => filter === 'all' || (filter === 'wrong' ? quiz.status === 'answered_wrong' : quiz.status === 'unanswered'))
  // Keep the just-graded question on screen even if it leaves the "unanswered" filter.
  const selectedQuiz = quizzes.find(quiz => quiz.quiz_id === selectedId) || filteredQuizzes[0]
  const selectedIndex = quizzes.findIndex(quiz => quiz.quiz_id === selectedQuiz?.quiz_id)
  const navIndex = filteredQuizzes.findIndex(quiz => quiz.quiz_id === selectedQuiz?.quiz_id)

  useLayoutEffect(() => {
    if (!active) return
    const reader = readingRef.current
    if (!reader) return
    // This page stays mounted while hidden. Wait until its visible layout exists.
    const frame = requestAnimationFrame(() => {
      const review = reader.querySelector<HTMLElement>('.quiz-review')
      const top = reviewRequested && review ? review.getBoundingClientRect().top - reader.getBoundingClientRect().top + reader.scrollTop - 8 : 0
      reader.scrollTo({ top, behavior: 'instant' })
    })
    return () => cancelAnimationFrame(frame)
  }, [active, selectedQuiz?.quiz_id, selectedQuiz?.status, focus.token, reviewRequested, restoring, selectedQuiz?.correct_answer, reviewFetch.loading])

  useEffect(() => {
    if (!active || !selectedQuiz || selectedQuiz.status !== 'answered_wrong') return
    const quiz = selectedQuiz
    const { quiz_id: quizId, student_answer: savedAnswer } = quiz
    if (!savedAnswer?.trim()) return
    const controller = new AbortController()
    reviewController.current?.abort()
    reviewController.current = controller
    let current = true

    void (async () => {
      setReviewFetch({ quizId, loading: true, error: '' })
      try {
        let grade = grades[quizId] || quizGrade(quiz)
        if (!grade?.correct_answer && !quiz.correct_answer?.trim()) {
          // Re-grade the saved answer to restore server-provided answer/explanation.
          grade = await api.gradeQuiz(quizId, savedAnswer, quiz.session_id || undefined, quiz.practice_id)
          if (!current || controller.signal.aborted) return
          const hydrated = { ...quiz, correct: grade.correct, status: grade.correct ? 'answered_correct' as const : 'answered_wrong' as const,
            correct_answer: grade.correct_answer || quiz.correct_answer,
            explanation: quiz.explanation || grade.explanation,
            feedback: quiz.feedback || grade.feedback || grade.explanation || null }
          commitQuizzes(quizzesRef.current.map(item => item.quiz_id === quizId ? hydrated : item))
        }
        if (!grade) throw new Error('暂时无法读取这道题的判题信息。')
        if (grade.correct || quiz.full_review?.trim()) {
          setReviewFetch({ quizId, loading: false, error: '' })
          return
        }
        const fullReview = await requestFullReview(quiz, savedAnswer, grade, controller.signal, quiz.session_id || quiz.source_session_id || '')
        if (!current || controller.signal.aborted) return
        commitQuizzes(quizzesRef.current.map(item => item.quiz_id === quizId ? { ...item, full_review: fullReview } : item))
        setReviewFetch({ quizId, loading: false, error: '' })
      } catch (reason) {
        if (!current || controller.signal.aborted) return
        setReviewFetch({ quizId, loading: false, error: reason instanceof Error ? reason.message : '完整讲评生成失败，请重试。' })
      }
    })()
    return () => {
      current = false
      controller.abort()
      if (reviewController.current === controller) reviewController.current = null
    }
  }, [active, selectedQuiz?.quiz_id, selectedQuiz?.session_id, selectedQuiz?.source_session_id, selectedQuiz?.status, selectedQuiz?.student_answer, selectedQuiz?.correct_answer, selectedQuiz?.full_review, reviewRetry])

  function selectQuestion(id: string) {
    setSelectedId(id)
    setReviewRequested(false)
  }

  function changeFilter(next: Filter) {
    setFilter(next)
    selectQuestion('')
  }

  return (
    <section className="practice-view">
      <div className="practice-heading">
        <div>
          <div className="welcome-kicker"><span className="sparkle"><Target size={14} /></span>学以致用，练出真本领</div>
          <h1>课程练习</h1>
          <p>选择知识点、题型和数量，生成专属练习。</p>
        </div>
        <div className="practice-decoration"><div className="deco-circle"><BookOpen size={27} /></div><span className="deco-spark">✳</span></div>
      </div>

      {quizzes.length > 0 && <button type="button" className="customize-toggle" aria-expanded={customizeOpen} onClick={() => setCustomizeOpen(value => !value)}><Plus size={14} />{customizeOpen ? '收起出题设置' : '再生成一组练习'}<ChevronDown size={14} /></button>}
      <div className="practice-layout">
        <div className={`practice-form-card ${quizzes.length && !customizeOpen ? 'mobile-collapsed' : ''}`}>
          <div className="card-title-row"><span className="step-number">01</span><div><h2>定制你的练习</h2><p>从最近学过的内容开始吧</p></div></div>
          <form onSubmit={generateQuiz} className="quiz-form">
            <label htmlFor="topic">知识点 / 课程主题</label>
            <input id="topic" value={topic} onChange={event => setTopic(event.target.value)} placeholder="例如：Linux 文件权限、Nginx 负载均衡" maxLength={100} required />
            <label htmlFor="type">题目类型</label>
            <div className="select-wrap"><select id="type" value={questionType} onChange={event => setQuestionType(event.target.value as QuizType)}><option value="single_choice">单选题</option><option value="true_false">判断题</option><option value="fill_blank">填空题</option></select><ChevronDown size={16} /></div>
            <label id="count-label">出题数量</label>
            <div className="count-stepper" role="group" aria-labelledby="count-label"><button type="button" aria-label="减少题目数量" onClick={() => setCount(value => Math.max(1, value - 1))} disabled={count <= 1}><Minus size={15} /></button><output aria-live="polite"><strong>{count}</strong><span>道题</span></output><button type="button" aria-label="增加题目数量" onClick={() => setCount(value => Math.min(5, value + 1))} disabled={count >= 5}><Plus size={15} /></button></div>
            <button className="generate-button" disabled={!topic.trim() || busy}><Sparkles size={17} />{busy ? '正在生成…' : `生成 ${count} 道练习题`}<ArrowRight size={16} /></button>
          </form>
          <div className="topic-suggestions"><span>试试这些</span>{['Linux', 'Nginx', '网络基础'].map(item => <button key={item} onClick={() => setTopic(item)}>{item}</button>)}</div>
        </div>

        <div className="practice-workspace">
          {quizzes.length > 0 && <div className="practice-progress">
            <div><span className="review-kicker">YOUR PRACTICE</span><h2>一题一练，逐步掌握</h2></div>
            <div className="progress-tally"><strong>{answeredCount}<span> / {quizzes.length}</span></strong><small>已完成 · {wrongCount} 道待巩固</small></div>
            <progress value={answeredCount} max={quizzes.length} aria-label="答题进度" />
          </div>}
          {quizzes.length > 0 && <div className="question-navigation">
            <div className="quiz-filters" role="group" aria-label="筛选题目">
              {([['all', '全部', quizzes.length], ['unanswered', '未作答', quizzes.length - answeredCount], ['wrong', '错题', wrongCount]] as const).map(([key, label, amount]) =>
                <button type="button" key={key} aria-pressed={filter === key} onClick={() => changeFilter(key)}>{label}<span>{amount}</span></button>)}
            </div>
            <div className="question-number-list" role="group" aria-label="题号导航">
              {filteredQuizzes.map(quiz => <button key={quiz.quiz_id} type="button" className={`question-number ${quiz.status} ${selectedQuiz?.quiz_id === quiz.quiz_id ? 'active' : ''}`}
                aria-label={`第 ${quizzes.indexOf(quiz) + 1} 题，${quiz.status === 'unanswered' ? '未作答' : quiz.status === 'answered_wrong' ? '答错' : '答对'}`}
                aria-pressed={selectedQuiz?.quiz_id === quiz.quiz_id} onClick={() => selectQuestion(quiz.quiz_id)}>{quizzes.indexOf(quiz) + 1}</button>)}
            </div>
            <div className="question-legend"><span>○ 未答</span><span>✓ 已掌握</span><span>· 待巩固</span></div>
          </div>}
          {selectedQuiz && selectedQuiz.status !== 'unanswered' && <div className="review-shortcuts" role="group" aria-label="阅读定位">
            <button type="button" aria-pressed={!reviewRequested} onClick={() => setReviewRequested(false)}>题目与作答</button>
            <button type="button" aria-pressed={reviewRequested} onClick={() => setReviewRequested(true)}>{selectedQuiz.status === 'answered_wrong' ? '错题讲评' : '作答回顾'}</button>
          </div>}
          <div className="question-area practice-reader" ref={readingRef}>
            {!quizzes.length && !busy && !restoring && <div className="empty-question"><div className="empty-art"><div className="empty-art-ring" /><BookOpen size={34} /><span>✦</span></div><h3>下一组练习，由你开启</h3><p>从左侧定制练习，或在聊天中请助手出题。<br />题目、作答与讲评都会集中在这里。</p><div className="empty-meta"><Clock3 size={14} />一次生成 1–5 道题，按自己的节奏练习</div></div>}
            {(busy || restoring || agentGenerating) && <div className="practice-loading" role="status"><Sparkles size={16} />{agentGenerating ? '助手已识别出题需求，正在准备题目…' : restoring ? '正在同步全局练习列表…' : `正在为你准备 ${count} 道题…`}</div>}
            {quizzes.length > 0 && !selectedQuiz && <div className="empty-question"><CheckCircle2 size={28} /><h3>{filter === 'wrong' ? '目前没有错题' : '这个分类中没有题目'}</h3><p>切换到全部题目，继续你的学习。</p><button type="button" className="next-question" onClick={() => changeFilter('all')}>查看全部<ArrowRight size={14} /></button></div>}
            {selectedQuiz && <QuizCard key={selectedQuiz.quiz_id} quiz={selectedQuiz} index={selectedIndex + 1} total={quizzes.length}
              answer={answers[selectedQuiz.quiz_id] ?? selectedQuiz.student_answer ?? ''}
              reviewLoading={selectedQuiz.status === 'answered_wrong' && !selectedQuiz.correct_answer && reviewFetch.quizId === selectedQuiz.quiz_id && reviewFetch.loading}
              reviewError={selectedQuiz.status === 'answered_wrong' && reviewFetch.quizId === selectedQuiz.quiz_id ? reviewFetch.error : ''}
              reviewGenerating={reviewFetch.quizId === selectedQuiz.quiz_id && reviewFetch.loading}
              onGenerateFullReview={selectedQuiz.status === 'answered_wrong' && selectedQuiz.student_answer?.trim() && !reviewFetch.loading ? () => setReviewRetry(value => value + 1) : undefined}
              onRetryReview={selectedQuiz.student_answer?.trim() ? () => setReviewRetry(value => value + 1) : undefined}
              grade={grades[selectedQuiz.quiz_id] || quizGrade(selectedQuiz)} grading={gradingId === selectedQuiz.quiz_id} busy={Boolean(gradingId) || deletingQuiz}
              onAnswerChange={value => setAnswers(current => ({ ...current, [selectedQuiz.quiz_id]: value }))}
              onSubmit={() => void submitAnswer(selectedQuiz)}
              onDelete={selectedQuiz.practice_id || selectedQuiz.session_id ? () => setQuizToDelete(selectedQuiz.quiz_id) : undefined} />}
          </div>
          {filteredQuizzes.length > 0 && <div className="question-pager">
            <button type="button" disabled={navIndex <= 0} onClick={() => selectQuestion(filteredQuizzes[navIndex - 1].quiz_id)}><ArrowLeft size={14} />上一题</button>
            <span>{navIndex < 0 ? '本题已完成，可继续下一题' : `${navIndex + 1} / ${filteredQuizzes.length}`}</span>
            <button type="button" disabled={navIndex >= filteredQuizzes.length - 1} onClick={() => selectQuestion(filteredQuizzes[navIndex + 1].quiz_id)}>下一题<ArrowRight size={14} /></button>
          </div>}
          {error && <div className="error-note quiz-error"><CircleHelp size={16} />{error}<button onClick={() => setError('')} aria-label="关闭"><X size={14} /></button></div>}
        </div>
      </div>
      <div className="practice-footnote"><ArrowLeft size={15} /><span>练习内容基于课程资料生成，答案由系统自动判定。</span></div>
      <ConfirmDialog open={Boolean(quizToDelete)} title="删除这道题？" message="删除后，这道题会从全局练习列表中移除。" busy={deletingQuiz} onCancel={() => setQuizToDelete('')} onConfirm={() => void deleteQuiz()} />
    </section>
  )
}
