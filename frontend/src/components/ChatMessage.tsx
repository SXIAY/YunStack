import { ArrowRight, BookOpen, CircleAlert, RotateCcw, Sparkles } from 'lucide-react'
import type { ChatLine } from '../lib/chat-state'
import ResponseProgress from './ResponseProgress'
import MarkdownContent from './MarkdownContent'

type Props = {
  line: ChatLine
  busy: boolean
  slow: boolean
  onSend: (text: string) => void
  onRetry?: () => void
  onOpenPractice: (quizIds: string[], review: boolean) => void
  onOpenPracticeIntent: () => void
}

export default function ChatMessage({ line, busy, slow, onSend, onRetry, onOpenPractice, onOpenPracticeIntent }: Props) {
  if (line.role === 'user') return <div className="message-row user"><div className="message-content"><div className="user-bubble">{line.content}</div></div></div>
  const quizIds = line.practiceQuizIds || line.quizzes?.map(quiz => quiz.quiz_id) || (line.quiz ? [line.quiz.quiz_id] : line.grade ? [line.grade.quiz_id] : [])
  const practice = quizIds.length > 0 || Boolean(line.grade)
  const review = line.practiceLabel === 'review' || Boolean(line.grade)
  // Question and grading details belong on the practice page; full reviews open in its modal.
  const content = practice ? '' : line.content
  const interrupted = line.status === 'error' || line.status === 'stopped'
  return <div className="message-row assistant">
    <div className="assistant-avatar"><Sparkles size={16} /></div>
    <div className="message-content">
      {line.id === 'welcome' && <div className="message-label">云栈助手</div>}
      <ResponseProgress line={line} slow={slow} />
      {content && <div className="assistant-bubble"><MarkdownContent>{content}</MarkdownContent></div>}
      {line.quizIntent && <button className="practice-link-card intent-link-card" type="button"
        onClick={() => quizIds.length ? onOpenPractice(quizIds, false) : onOpenPracticeIntent()}>
        <span className="practice-link-icon"><BookOpen size={19} /></span>
        <span><strong>{quizIds.length ? `练习题已生成（${quizIds.length} 道）` : '已识别出题需求'}</strong>
          <small>{quizIds.length ? '点击进入课程练习，查看并开始作答' : '点击进入课程练习，题目生成后可在这里查看'}</small></span>
        <ArrowRight size={16} />
      </button>}
      {practice && !line.quizIntent && <button className="practice-link-card" type="button" onClick={() => onOpenPractice(quizIds, review)}>
        <span className="practice-link-icon"><BookOpen size={19} /></span>
        <span><strong>{review ? '作答结果已记录' : `已准备 ${quizIds.length} 道练习`}</strong>
          <small>{review ? '查看完整讲评与正确答案' : '前往课程练习，开始作答或继续练习'}</small></span>
        <ArrowRight size={16} />
      </button>}
      {interrupted && <div className={`response-notice ${line.status === 'stopped' ? 'is-stopped' : 'is-error'}`} role="status">
        <div><CircleAlert size={14} /><span>{line.status === 'stopped'
          ? (line.content ? '已停止生成，已保留收到的内容。' : '已停止生成。')
          : (line.content ? '回复中断，已保留收到的内容。' : '暂时未能获取回复。')}</span></div>
        {line.status === 'error' && line.error && <p>{line.error}</p>}
        {onRetry && <button type="button" disabled={busy} onClick={onRetry} title="重试将重新生成本条回复"><RotateCcw size={12} />重新生成</button>}
      </div>}
      {line.status === 'done' && line.content.includes('当前没有待答的题') &&
        <button className="next-question" type="button" disabled={busy} onClick={() => onSend('请出一道云计算基础的单选题')}>出一道题<ArrowRight size={13} /></button>}
      {line.sources && Object.keys(line.sources).length > 0 && <div className="sources"><span>参考资料</span>
        {Object.entries(line.sources).map(([name, detail]) => <span className="source-chip" key={name} title={detail}>{name}</span>)}
      </div>}
    </div>
  </div>
}
