import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import ts from 'typescript'
const source = await readFile(new URL('../src/lib/quiz-state.ts', import.meta.url), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } })
const { restoreChatLines, sessionQuizzes, mergeQuizzes, quizGrade } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)
const question = { quiz_id: 'q1', question_type: 'single_choice', question: '**测试题干**', options: { A: '甲', B: '乙' }, status: 'answered_wrong', student_answer: 'A', correct: false, feedback: '## 错题讲评\n\n详细原因' }

test('restoring folds exact questions into a generated-practice link and hides full reviews', () => {
  const result = restoreChatLines({ session_id: 's1', quizzes: [question], history: [
    { role: 'user', content: '出题' }, { role: 'assistant', content: question.question },
    { role: 'user', content: 'A' }, { role: 'assistant', content: question.feedback },
    { role: 'assistant', content: '错题讲评这个功能可以帮助学习，不是题目记录。' },
  ] })
  assert.equal(result.length, 4)
  assert.equal(result[1].content, '')
  assert.equal(result[1].quizIntent, true)
  assert.deepEqual(result[1].practiceQuizIds, ['q1'])
  assert.equal(result[2].content, 'A')
  assert.match(result[3].content, /功能可以帮助学习/)
  assert.ok(result.every(line => !line.quiz && !line.grade && !line.sources))
})
test('active quiz is deduplicated and remains available only in the practice view', () => {
  const data = { session_id: 's1', history: [], quizzes: [question, question], active_quiz: question }
  assert.equal(sessionQuizzes(data).length, 1)
  // No assistant history entry means there should be no duplicate card on restore.
  assert.equal(restoreChatLines(data).length, 0)
  assert.deepEqual(restoreChatLines({ session_id: 'empty', history: [] }), [])
})
test('a stale unanswered snapshot never overwrites a graded question', () => {
  const stale = { ...question, status: 'unanswered', correct: null, student_answer: null, feedback: null }
  assert.deepEqual(mergeQuizzes([question], [stale]), [question])
  assert.deepEqual(mergeQuizzes([stale], [question]), [question])
  assert.equal(quizGrade(question).correct, false)
  assert.equal(quizGrade(question).correct_answer, undefined)
  assert.equal(quizGrade(stale), undefined)
})


test('partial or empty session snapshots preserve returned correct answers and full reviews', () => {
  const detailed = { ...question, correct_answer: 'B', explanation: '标准解析' }
  for (const missing of [{}, { correct_answer: undefined, explanation: undefined }, { correct_answer: null, explanation: '', feedback: null }]) {
    const [merged] = mergeQuizzes([detailed], [{ ...question, ...missing }])
    assert.equal(merged.correct_answer, 'B')
    assert.equal(merged.explanation, '标准解析')
    assert.equal(merged.feedback, question.feedback)
  }
  const [updated] = mergeQuizzes([detailed], [{ ...detailed, feedback: '服务器返回的最新完整讲评' }])
  assert.equal(updated.feedback, '服务器返回的最新完整讲评')
})

test('review-generation transcript is hidden from restored chat, including its internal prompt', () => {
  const lines = restoreChatLines({ session_id: 's2', quizzes: [question], history: [
    { role: 'user', content: '普通提问' },
    { role: 'assistant', content: '普通回答' },
    { role: 'user', content: '[[YUNSTACK_FULL_REVIEW:q1]]\n内部讲评请求内容' },
    { role: 'assistant', content: '这是完整讲评正文' },
    { role: 'assistant', content: '后续普通回答' },
  ] })
  assert.deepEqual(lines.map(line => line.content), ['普通提问', '普通回答', '后续普通回答'])
})


test('restored full review is recovered from its marked history pair without appearing in chat', () => {
  const data = { session_id: 's3', quizzes: [{ ...question, feedback: '短解析' }], history: [
    { role: 'user', content: '[[YUNSTACK_FULL_REVIEW:q1]]\n内部生成讲评请求' },
    { role: 'assistant', content: '## 完整讲评\n\n完整 Markdown 正文' },
  ] }
  const [restored] = sessionQuizzes(data)
  assert.equal(restored.feedback, '## 完整讲评\n\n完整 Markdown 正文')
  assert.equal(restored.full_review, true)
  assert.deepEqual(restoreChatLines(data), [])
})
