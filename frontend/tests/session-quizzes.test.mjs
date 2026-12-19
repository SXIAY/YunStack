import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const root = new URL('../src/', import.meta.url)
const api = await readFile(new URL('lib/api.ts', root), 'utf8')
const app = await readFile(new URL('App.tsx', root), 'utf8')
const chat = await readFile(new URL('components/ChatPage.tsx', root), 'utf8')
const message = await readFile(new URL('components/ChatMessage.tsx', root), 'utf8')
const practice = await readFile(new URL('components/PracticePage.tsx', root), 'utf8')
const quizCard = await readFile(new URL('components/QuizCard.tsx', root), 'utf8')

test('session quiz API supports persistence, grading, and deletion', () => {
  assert.match(api, /SessionQuizStatus = 'unanswered' \| 'answered_correct' \| 'answered_wrong'/)
  assert.match(api, /quizzes\?: SessionQuizItem\[\]/)
  assert.match(api, /createQuiz: .*session_id\?: string/)
  assert.match(api, /gradeQuiz: .*session_id\?: string, practice_id\?: string \| null/)
  assert.match(api, /deletePracticeQuiz:/)
  assert.match(api, /deleteSessionQuiz:/)
  assert.match(api, /deleteSession:/)
})

test('chat links to practice instead of restoring full question cards', () => {
  assert.match(chat, /restoreChatLines\(data\)/)
  assert.match(chat, /sessionQuizzes\(data\)/)
  assert.match(chat, /function upsertQuiz/)
  assert.match(chat, /metadataQuizzes/)
  assert.match(chat, /conversation\.quizzes\.map\(quiz => \(\{[\s\S]*?session_id: quiz\.session_id \|\| conversation\.sessionId \|\| null/)
  assert.match(chat, /onOpenPractice/)
  assert.match(app, /function handleQuizPrepared[\s\S]*?session_id: quiz\.session_id \|\| sessionId \|\| null/)
  assert.match(app, /onQuizzesChanged=\{quizzes => setPracticeEntryQuizzes\(current => mergeQuizzes\(current, quizzes\)\)\}/)
  assert.doesNotMatch(message, /<QuizCard/)
  assert.match(message, /practice-link-card/)
  assert.match(message, /const content = practice \? '' : line.content/)
  assert.match(quizCard, /quiz-review/)
  assert.match(quizCard, /role=\"dialog\"/)
})

test('standalone practice passes the current session to quiz endpoints', () => {
  assert.match(practice, /createQuiz\(topic\.trim\(\), questionType, count, sessionId \|\| undefined\)/)
  assert.match(practice, /gradeQuiz\(quiz\.quiz_id, answer, quiz\.session_id \|\| undefined, quiz\.practice_id\)/)
})

