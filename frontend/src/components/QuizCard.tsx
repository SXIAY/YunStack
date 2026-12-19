import { useEffect, useState } from 'react'
import { ArrowRight, Check, CircleAlert, Eye, Trash2, X } from 'lucide-react'
import type { Grade, QuizType, SessionQuizItem } from '../lib/api'
import MarkdownContent from './MarkdownContent'

const typeNames: Record<QuizType, string> = {
  single_choice: '单选题', true_false: '判断题', fill_blank: '填空题', short_answer: '简答题',
}

type Props = {
  quiz: SessionQuizItem
  busy?: boolean
  answer: string
  grade?: Grade
  grading?: boolean
  reviewLoading?: boolean
  reviewError?: string
  reviewGenerating?: boolean
  onGenerateFullReview?: () => void
  onRetryReview?: () => void
  index: number
  total: number
  onAnswerChange: (answer: string) => void
  onSubmit: () => void
  onDelete?: () => void
}

export default function QuizCard({ quiz, busy = false, answer, grade, grading = false,
  index, total, onAnswerChange, onSubmit, onDelete, reviewLoading = false, reviewError = '', reviewGenerating = false, onGenerateFullReview, onRetryReview }: Props) {
  const [reviewOpen, setReviewOpen] = useState(false)
  useEffect(() => {
    if (!reviewOpen) return
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === 'Escape') setReviewOpen(false) }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [reviewOpen])

  const answered = quiz.status !== 'unanswered' || quiz.student_answer != null || quiz.correct != null || grade !== undefined
  const correct = grade?.correct ?? quiz.correct
  const feedback = quiz.feedback || grade?.feedback || ''
  const explanation = grade?.explanation || quiz.explanation || ''
  const fullReview = quiz.full_review?.trim() || ''
  // Grading endpoints sometimes return the same explanation in both fields.
  const distinctFeedback = !fullReview && feedback.trim() !== explanation.trim() ? feedback : ''
  const correctAnswer = grade?.correct_answer || quiz.correct_answer || ''
  const hasReview = Boolean(explanation || distinctFeedback || fullReview)
  const correctKey = quiz.question_type === 'single_choice'
    ? Object.keys(quiz.options || {}).find(key => key.toUpperCase() === correctAnswer.trim().toUpperCase())
    : quiz.question_type === 'true_false' && ['true', 'false'].includes(correctAnswer.trim().toLowerCase())
      ? correctAnswer.trim().toLowerCase() : undefined
  const answerDisplay = correctKey
    ? quiz.question_type === 'true_false' ? (correctKey === 'true' ? '正确（true）' : '错误（false）')
      : `**${correctKey}** · ${quiz.options?.[correctKey] || ''}`
    : correctAnswer
  const options = quiz.question_type === 'true_false'
    ? [['true', '正确'], ['false', '错误']]
    : Object.entries(quiz.options || {})

  return <article className="question-card">
    <div className="question-topline">
      <span className="question-tag">{typeNames[quiz.question_type] || '练习题'}</span>
      <span className="question-index">第 {index} 题 <span>·</span> 共 {total} 题</span>
      {onDelete && <button className="quiz-delete" type="button" onClick={onDelete} aria-label="删除题目" title="删除题目"><Trash2 size={14} /></button>}
    </div>
    <div className="quiz-question practice-question"><MarkdownContent>{quiz.question}</MarkdownContent></div>
    <form onSubmit={event => { event.preventDefault(); onSubmit() }}>
      {(quiz.question_type === 'single_choice' || quiz.question_type === 'true_false') && <div className={`answer-options ${quiz.question_type === 'true_false' ? 'two-options' : ''}`}>
        {options.map(([key, value]) => <button type="button" key={key} disabled={answered || busy}
          onClick={() => onAnswerChange(key)} aria-pressed={answer === key}
          className={`answer-option ${answer === key ? 'selected' : ''} ${answered && (key === correctKey || answer === key && correct === true) ? 'is-correct' : answered && answer === key && correct === false ? 'is-wrong' : ''}`}>
          <span className="option-key">{key === 'true' ? '✓' : key === 'false' ? '×' : key}</span>
          <span className="option-content"><MarkdownContent>{value}</MarkdownContent></span>
          {answered && key === correctKey ? <Check size={16} className="option-check" aria-label="正确选项" />
            : answer === key && (answered && correct === false ? <X size={16} className="option-check option-error" /> : <Check size={16} className="option-check" />)}
        </button>)}
      </div>}
      {(quiz.question_type === 'fill_blank' || quiz.question_type === 'short_answer') && <textarea className="answer-input" value={answer}
        onChange={event => onAnswerChange(event.target.value)} aria-label="填写答案" placeholder="在这里填写你的答案…" disabled={answered || busy} rows={3} />}
      {!answered && <button className="submit-answer" disabled={!answer.trim() || busy}>
        {grading ? '正在判题…' : '提交答案'}<ArrowRight size={16} />
      </button>}
    </form>
    {answered && <>
      <div className={`grade-banner ${correct === true ? 'good' : 'try-again'}`} role="status">
        <span className="grade-icon">{correct === true ? <Check size={18} /> : <CircleAlert size={18} />}</span>
        <div><strong>{correct === true ? '回答正确' : correct === false ? '这道题需要再巩固一下' : '已记录本次作答'}</strong>
          <p>{correct === true ? '已掌握这个知识点，继续下一题吧。' : correct === false ? '先看看下方讲评，再继续练习。' : '判题结果以服务端返回为准。'}</p></div>
      </div>
      {correct === false && <div className="answer-result-summary" role="status">
        <strong>本题正确答案</strong>
        {correctAnswer ? <MarkdownContent>{answerDisplay}</MarkdownContent>
          : <span>{reviewLoading ? '正在读取答案与解析…' : '此记录暂未返回正确答案。'}</span>}
      </div>}
      <section className="quiz-review" aria-label={correct === false ? '错题讲评' : '题目解析'}>
        <div className="review-heading"><span className="review-kicker">REVIEW & LEARN</span><h3>{correct === false ? '错题讲评' : '作答回顾'}</h3></div>
        <div className="review-answer"><span>你的答案</span><MarkdownContent>{quiz.student_answer || answer || '未提供'}</MarkdownContent></div>
        {correctAnswer && <div className="review-answer standard-answer"><span>正确答案</span><MarkdownContent>{answerDisplay}</MarkdownContent></div>}
        {reviewLoading && <p className="review-loading" role="status">正在读取已保存作答的答案与解析…</p>}
        {reviewError && <div className="review-load-error" role="status"><span>{reviewError}</span>
          {onRetryReview && <button type="button" onClick={onRetryReview}>重新读取</button>}</div>}
        {explanation && <div className="review-prose"><h4>解析</h4><MarkdownContent>{explanation}</MarkdownContent></div>}
        {distinctFeedback && !fullReview && <div className="review-prose"><h4>讲评</h4><MarkdownContent>{distinctFeedback}</MarkdownContent></div>}
        {fullReview && <button className="generate-review-button" type="button" onClick={() => setReviewOpen(true)}><Eye size={15} />查看完整讲评</button>}
        {correct === false && !fullReview && reviewGenerating && <p className="review-loading" role="status">正在生成完整讲评…</p>}
        {correct === false && !fullReview && !reviewGenerating && onGenerateFullReview && <button className="generate-review-button" type="button" onClick={onGenerateFullReview}>生成完整讲评</button>}
        {correct === false && reviewError && <p className="review-error" role="status">{reviewError}</p>}
        {correct === false && !hasReview && !reviewLoading && !reviewGenerating && !reviewError && <p className="review-unavailable">尚未生成完整讲评。你可以点击上方按钮生成。</p>}
      </section>
    </>}
    {reviewOpen && fullReview && <div className="review-modal-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) setReviewOpen(false) }}>
      <section className="review-modal" role="dialog" aria-modal="true" aria-labelledby={`full-review-title-${quiz.quiz_id}`}>
        <header className="review-modal-header"><div><span>REVIEW & LEARN</span><h2 id={`full-review-title-${quiz.quiz_id}`}>完整讲评</h2></div><button type="button" aria-label="关闭完整讲评" onClick={() => setReviewOpen(false)}><X size={19} /></button></header>
        <div className="review-modal-body"><MarkdownContent>{fullReview}</MarkdownContent></div>
      </section>
    </div>}
  </article>
}
