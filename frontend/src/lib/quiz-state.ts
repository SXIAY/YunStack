import type { Grade, RestoredSession, SessionQuizItem } from './api'
import type { ChatLine } from './chat-state'

export function normalizeQuiz(quiz: Pick<SessionQuizItem, 'quiz_id' | 'question_type' | 'question'> & Partial<SessionQuizItem>): SessionQuizItem {
  return { ...quiz, status: quiz.status || 'unanswered', student_answer: quiz.student_answer ?? null,
    correct: quiz.correct ?? null, feedback: quiz.feedback ?? null, full_review: quiz.full_review ?? null }
}

export function sessionQuizzes(data: RestoredSession): SessionQuizItem[] {
  const quizzes = new Map((data.quizzes || []).map(quiz => [quiz.quiz_id, normalizeQuiz({ ...quiz, session_id: data.session_id })]))
  if (data.active_quiz && !quizzes.has(data.active_quiz.quiz_id)) {
    quizzes.set(data.active_quiz.quiz_id, normalizeQuiz({ ...data.active_quiz, session_id: data.session_id }))
  }
  // Older full reviews may exist only in chat history. Reattach those replies for
  // backward compatibility; new reviews are read from the practice API/database.
  for (let index = 0; index < data.history.length; index += 1) {
    const message = data.history[index]
    if (message.role !== 'user') continue
    const reviewRequest = message.content.match(/^\s*\[\[YUNSTACK_FULL_REVIEW:([^\]]+)\]\]/)
    if (!reviewRequest) continue
    const response = data.history.slice(index + 1).find(item => item.role === 'assistant')
    if (!response?.content.trim()) continue
    const quiz = quizzes.get(reviewRequest[1])
    if (quiz) quizzes.set(quiz.quiz_id, { ...quiz, feedback: response.content, full_review: response.content })
  }
  return [...quizzes.values()]
}

export function mergeQuizzes(current: SessionQuizItem[], incoming: SessionQuizItem[]): SessionQuizItem[] {
  const merged = new Map(current.map(quiz => [quiz.quiz_id, quiz]))
  for (const quiz of incoming) {
    const previous = merged.get(quiz.quiz_id)
    // An early session snapshot must not undo an answer submitted while it was loading.
    if (previous && previous.status !== 'unanswered' && quiz.status === 'unanswered') continue
    const next = { ...previous, ...quiz }
    // Session snapshots omit grading details. Missing fields must not erase live results.
    for (const key of ['correct_answer', 'explanation', 'feedback', 'full_review'] as const) {
      if (!quiz[key]?.trim() && previous?.[key]?.trim()) next[key] = previous[key]
    }
    merged.set(quiz.quiz_id, next)
  }
  return [...merged.values()]
}

export function quizGrade(quiz: SessionQuizItem): Grade | undefined {
  if (quiz.correct == null) return undefined
  return { quiz_id: quiz.quiz_id, correct: quiz.correct, feedback: quiz.feedback,
    correct_answer: quiz.correct_answer, explanation: quiz.explanation }
}

export function restoreChatLines(data: RestoredSession): ChatLine[] {
  const quizzes = sessionQuizzes(data)
  let hideReviewResponse = false
  const lines: ChatLine[] = data.history.flatMap((message, index) => {
    const text = message.content.trim()
    if (message.role === 'user') {
      // Internal review prompts use the existing chat stream, but are not user-facing chat.
      const reviewRequest = text.match(/\[\[YUNSTACK_FULL_REVIEW:([^\]]+)\]\]/)
      hideReviewResponse = Boolean(reviewRequest)
      return hideReviewResponse ? [] : [{ id: `restored-${data.session_id}-${index}`, ...message, status: 'done' }]
    }
    if (hideReviewResponse) {
      hideReviewResponse = false
      return []
    }
    const line: ChatLine = { id: `restored-${data.session_id}-${index}`, ...message, status: 'done' }
    // Keep the question itself on the practice page, but retain a compact assistant
    // confirmation in chat so the generated response does not disappear on restore.
    const questionMatch = quizzes.filter(quiz => quiz.question.trim() === text && text !== '')
    if (questionMatch.length) {
      return [{
        ...line,
        content: '',
        quizIntent: true,
        practiceQuizIds: questionMatch.map(quiz => quiz.quiz_id),
        practiceLabel: 'questions',
        quizzes: questionMatch,
      }]
    }
    // Match actual returned feedback, not keywords: ordinary course explanations stay intact.
    const review = quizzes.filter(quiz => quiz.feedback?.trim() === text && text !== '')
    if (!review.length) return [line]
    return []
  })
  return lines
}
