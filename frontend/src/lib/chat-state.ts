import type { AgentStatus, ChatMetadata, Quiz, SessionQuizItem } from './api'

export type ResponseState = 'streaming' | 'done' | 'error' | 'stopped'
export type ChatLine = {
  id: string
  role: 'assistant' | 'user'
  content: string
  practiceQuizIds?: string[]
  quizIntent?: boolean
  practiceLabel?: 'questions' | 'review'
  sources?: Record<string, string>
  quiz?: Quiz | null
  quizzes?: SessionQuizItem[]
  grade?: ChatMetadata['grade']
  status?: ResponseState
  progress?: AgentStatus[]
  error?: string
  retryMessage?: string
}

export function progressText(step: AgentStatus): string {
  if (step.state === 'failed') return '该阶段未完成'
  const count = typeof step.count === 'number' && Number.isFinite(step.count) && step.count >= 0
    ? ` ${step.count} 条` : ''
  switch (step.stage) {
    case 'intent': return step.state === 'running' ? '正在处理你的问题…' : '请求已处理'
    case 'retrieval':
      if (step.state === 'running') return '正在检索相关课件…'
      return step.message || `已检索${count}候选片段`
    case 'reading': return step.state === 'running' ? '正在读取相关资料…' : `已读取${count}相关片段`
    case 'answering': return step.state === 'running' ? '正在生成回答…' : '回答已生成'
    default: return step.message
  }
}

export function currentProgress(line: ChatLine): string {
  if (line.content) return '正在生成回答…'
  const running = [...(line.progress || [])].reverse().find(step => step.state === 'running')
  return running ? progressText(running) : '正在处理你的问题…'
}

export function hasDetailedProgress(line: ChatLine): boolean {
  return Boolean(line.progress?.some(step => step.stage !== 'intent' && step.stage !== 'answering'))
}

// Suppress only standalone verdicts, never the substantive explanation.
export function gradeExplanation(content: string): string {
  return content.replace(/^\s*(?:[✓✔]\s*)?(?:答对了|回答正确|答错了|回答错误|这次没答对|答对了[，,]做得好)[。！!]?\s*(?:\n|$)/u, '').trim()
}
