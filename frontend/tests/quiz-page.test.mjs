import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const root = new URL('../src/', import.meta.url)
const app = await readFile(new URL('App.tsx', root), 'utf8')
const chat = await readFile(new URL('components/ChatPage.tsx', root), 'utf8')
const practice = await readFile(new URL('components/PracticePage.tsx', root), 'utf8')
const card = await readFile(new URL('components/QuizCard.tsx', root), 'utf8')
const message = await readFile(new URL('components/ChatMessage.tsx', root), 'utf8')

 test('detected quiz intent shows an explicit chat link and waits for the user to navigate', () => {
  assert.match(chat, /onQuizPrepared/)
  assert.match(chat, /onQuizIntentNavigate/)
  assert.match(chat, /line\.quizIntent && quizIds\.length === 0/)
  assert.match(message, /已识别出题需求/)
  assert.match(message, /点击进入课程练习/)
  assert.match(app, /function handleQuizIntentNavigate/)
  assert.match(app, /if \(segments\[0\] === 'practice'\)/)
  assert.match(app, /if \(segments\[0\] === 'chat'\)/)
  assert.match(app, /function chatPath\(sessionId: string\)/)
  assert.match(chat, /Existing conversations are restored[\s\S]*?URL contains their session id/)
  assert.match(app, /navigate\('\/practice'\)/)
})

test('quiz statements and grading feedback use the shared Markdown renderer', () => {
  assert.equal((card.match(/<MarkdownContent>/g) || []).length >= 4, true)
  assert.match(message, /<MarkdownContent>\{content\}<\/MarkdownContent>/)
})

test('quiz deletion uses in-app confirmation instead of native browser confirmation', () => {
  for (const source of [practice]) {
    assert.doesNotMatch(source, /window\.confirm\(/)
    assert.match(source, /<ConfirmDialog/)
  }
})

test('quiz cards keep a white reading surface in every answer state', async () => {
  const css = await readFile(new URL('styles.css', root), 'utf8')
  for (const selector of ['.inline-quiz', '.inline-quiz.quiz-status-answered_correct', '.inline-quiz.quiz-status-answered_wrong']) {
    const block = css.slice(css.indexOf(`${selector} {`)).split('}')[0]
    assert.match(block, /background: #fff;/)
  }
  assert.match(css, /\.is-wrong\s*\{[^}]*background: #fff6f3/)
})
