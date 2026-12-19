import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const root = new URL('../src/', import.meta.url)
const practice = await readFile(new URL('components/PracticePage.tsx', root), 'utf8')
const quizCard = await readFile(new URL('components/QuizCard.tsx', root), 'utf8')
const api = await readFile(new URL('lib/api.ts', root), 'utf8')

test('practice quantity control is bounded to 1–5 and exposes accessible +/- controls', () => {
  assert.match(practice, /Math\.max\(1, value - 1\)/)
  assert.match(practice, /Math\.min\(5, value \+ 1\)/)
  assert.match(practice, /aria-label="减少题目数量"/)
  assert.match(practice, /aria-label="增加题目数量"/)
  assert.match(practice, /<output aria-live="polite">/)
})

test('wrong grading response renders its correct answer and explanation', () => {
  assert.match(api, /correct_answer\?: string \| null/)
  assert.match(api, /explanation\?: string \| null/)
  assert.match(quizCard, /correctAnswer &&/)
  assert.match(quizCard, /grade\?\.correct_answer \|\| quiz\.correct_answer/)
  assert.match(quizCard, /explanation &&/)
  assert.match(practice, /api\.gradeQuiz\(quizId, savedAnswer, quiz\.session_id \|\| undefined, quiz\.practice_id\)/)
  assert.match(practice, /if \(!active\) return/)
  assert.match(practice, /setGrades\(current => \(\{ \.\.\.current, \[quiz\.quiz_id\]: result \}\)\)/)
})
