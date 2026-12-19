import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { join, delimiter } from 'node:path'
let chromium
for (const base of [process.cwd(), ...(process.env.PATH || '').split(delimiter)]) {
  try { ({ chromium } = createRequire(join(base, '__review_resolver.cjs'))('playwright')); break } catch { /* Try next runtime. */ }
}
assert.ok(chromium, 'Run with npm exec --yes --package=playwright -- node tests/verify-review-delete-ui.mjs')
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1280, height: 900 } })
const errors = []
page.on('pageerror', error => errors.push(error.message))
page.on('dialog', () => { throw new Error('Unexpected native browser dialog') })
const review = '## 完整讲评\n\n**重点**：完整内容只在模态框显示。\n\n| 项目 | 说明 |\n| --- | --- |\n| A | 错误原因 |\n\n' + Array.from({ length: 8 }, (_, i) => `### 要点 ${i + 1}\n\n这是完整讲评内容。`).join('\n\n')
const quiz = { quiz_id: 'q1', question_type: 'single_choice', question: '测试题目', options: { A: '错误答案', B: '正确答案' }, status: 'answered_wrong', correct: false, correct_answer: 'B', explanation: '短解析', student_answer: 'A', feedback: '短解析' }
const session = { session_id: 's1', history: [
  { role: 'user', content: '出题' }, { role: 'assistant', content: quiz.question },
  { role: 'user', content: 'A' }, { role: 'user', content: '[[YUNSTACK_FULL_REVIEW:q1]]\n内部请求' },
  { role: 'assistant', content: review },
], quizzes: [quiz], active_quiz: null }
let deleted = false
await page.route('**/api/**', async route => {
  const url = new URL(route.request().url())
  if (url.pathname === '/api/auth/me') return route.fulfill({ json: { user: { user_id: 'test-user', username: 'tester', display_name: '测试用户' } } })
  if (url.pathname === '/api/sessions') return route.fulfill({ json: { conversations: deleted ? [] : [{ session_id: 's1', title: '测试会话', preview: '完整讲评测试', message_count: 5 }] } })
  if (url.pathname === '/api/sessions/s1' && route.request().method() === 'DELETE') { deleted = true; return route.fulfill({ json: { ok: true, session_id: 's1' } }) }
  if (url.pathname === '/api/sessions/latest' || url.pathname === '/api/sessions/s1') return route.fulfill({ json: session })
  if (url.pathname === '/api/sessions/s1') return route.fulfill({ json: session })
  return route.fulfill({ status: 404, json: { detail: 'Not found' } })
})
try {
  await page.addInitScript(() => localStorage.setItem('yunstack.access_token', 'test-token'))
  await page.goto(process.env.UI_BASE_URL || 'http://localhost:5173')
  const chat = page.locator('.chat-view')
  await page.getByRole('navigation', { name: '主导航' }).getByRole('button', { name: '课程练习', exact: true }).click()
  const card = page.locator('.question-card')
  await card.getByRole('button', { name: '查看完整讲评' }).waitFor()
  assert.equal(await page.locator('.assistant-bubble').filter({ hasText: '这是完整讲评内容' }).count(), 0)
  await card.getByRole('button', { name: '查看完整讲评' }).click()
  const modal = page.getByRole('dialog', { name: '完整讲评' })
  await modal.waitFor()
  assert.match(await modal.innerText(), /这是完整讲评内容/)
  assert.equal(await modal.locator('table').count(), 1)
  await page.keyboard.press('Escape')
  await modal.waitFor({ state: 'detached' })
  const deleteButton = page.getByRole('button', { name: '删除对话：测试会话' })
  await deleteButton.click()
  const confirm = page.getByRole('alertdialog')
  await confirm.getByRole('button', { name: '取消' }).click()
  assert.equal(deleted, false)
  await deleteButton.click()
  await confirm.getByRole('button', { name: '删除', exact: true }).click()
  await page.getByText('对话已删除').waitFor()
  assert.equal(deleted, true)
  await page.locator('.chat-view .welcome-kicker').waitFor()
  assert.deepEqual(errors, [])
  console.log('PASS: refreshed full-review recovery, modal Markdown and Escape close, no review duplication in chat, custom delete confirmation and session deletion')
} finally { await browser.close() }

