import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { join, delimiter } from 'node:path'
import { fileURLToPath } from 'node:url'
let chromium
for (const base of [process.cwd(), ...(process.env.PATH || '').split(delimiter)]) {
  try { ({ chromium } = createRequire(join(base, '__ui_resolver.cjs'))('playwright')); break } catch { /* Try npm exec runtime. */ }
}
assert.ok(chromium, 'Run with: npm exec --yes --package=playwright -- node tests/verify-practice-ui.mjs')

const out = new URL('./artifacts/practice/', import.meta.url)
await mkdir(out, { recursive: true })
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 980 } })
const errors = []
page.on('pageerror', error => errors.push(error.message))
page.on('dialog', () => { throw new Error('Native dialog must not appear') })
const review = '## 为什么选 B？\n\n**关键点**：负载均衡不是单机备份。\n\n| 概念 | 含义 |\n| --- | --- |\n| upstream | 上游服务组 |\n\n```nginx\nupstream backend {\n  server 127.0.0.1:8080;\n}\n```\n\n' + Array.from({ length: 14 }, (_, i) => `### 知识回顾 ${i + 1}\n\n应根据请求分发策略理解课程概念，结合实际部署场景复习。`).join('\n\n')
const quiz = (id, question = `**练习 ${id}**：关于负载均衡，正确的是？`) => ({ quiz_id: id, question_type: 'single_choice', question, options: { A: '只处理**单机**备份', B: '将请求分发到多个节点', C: '仅缓存文件', D: '仅修改域名' }, status: 'unanswered', correct: null, student_answer: null, feedback: null })
const q1 = { ...quiz('q1'), status: 'answered_wrong', correct: false, student_answer: 'A', feedback: review }
let latestMissing = false
let session = { session_id: 's1', quizzes: [q1, quiz('q2')], active_quiz: quiz('q2'), history: [
  { role: 'user', content: '出题练习' }, { role: 'assistant', content: q1.question },
  { role: 'user', content: 'A' }, { role: 'assistant', content: review },
  { role: 'user', content: '解释进程' }, { role: 'assistant', content: '## 普通知识问答\n\n进程是运行中的程序。' },
] }
const event = (name, payload) => `event: ${name}\ndata: ${JSON.stringify(payload)}\n\n`
let mode = 'metadata'
const requests = []
await page.route('**/api/**', async route => {
  const request = route.request()
  const url = new URL(request.url())
  const json = body => route.fulfill({ json: body })
  if (url.pathname === '/api/auth/me') return json({ user: { user_id: 'test-user', username: 'tester', display_name: '测试用户' } })
  if (url.pathname === '/api/sessions') return json({ conversations: [
    { session_id: 's1', title: '负载均衡练习', preview: '练习与讲评', message_count: session.history.length },
    { session_id: 's2', title: '另一段对话', preview: '普通问答', message_count: 2 },
  ] })
  if (url.pathname === '/api/sessions/latest') {
    if (latestMissing) return route.fulfill({ status: 404, json: { detail: 'No session' } })
    return json(session)
  }
  if (url.pathname === '/api/sessions/s1') return json(session)
  if (url.pathname === '/api/sessions/s2') return json({ session_id: 's2', history: [{ role: 'user', content: '另一个会话' }, { role: 'assistant', content: '这是另一个会话的回答。' }], quizzes: [], active_quiz: null })
  if (url.pathname === '/api/course/quiz/grade') {
    const payload = request.postDataJSON()
    assert.ok(payload.session_id === 's1' || payload.session_id === undefined)
    const grade = { quiz_id: payload.quiz_id, correct: false, correct_answer: 'B', explanation: '## 回顾\n\n请求会分发给多个节点。', feedback: '## 回顾\n\n请求会分发给多个节点。' }
    if (payload.session_id) session.quizzes = session.quizzes.map(q => q.quiz_id === payload.quiz_id ? { ...q, status: 'answered_wrong', student_answer: payload.answer, correct: false, feedback: grade.explanation } : q)
    return json(grade)
  }
  if (url.pathname === '/api/course/quiz') {
    const payload = request.postDataJSON()
    assert.equal(payload.session_id, latestMissing ? undefined : 's1')
    const generated = quiz('from-form')
    session.quizzes.push(generated)
    return json(generated)
  }
  if (url.pathname === '/api/chat') {
    const payload = request.postDataJSON()
    requests.push(payload)
    assert.equal(payload.session_id, latestMissing ? undefined : 's1')
    const selectedMode = mode
    let generated = []
    if (selectedMode !== 'plain') {
      generated = selectedMode === 'metadata' ? [quiz('q3'), quiz('q4'), quiz('q5')] : [quiz(selectedMode)]
      session.quizzes.push(...generated)
    }
    let body = event('session', { session_id: 's1' }) + event('token', { text: generated[0]?.question || '普通回复，不应自动跳转。' })
    if (selectedMode === 'metadata' || selectedMode === 'delayed') body += event('metadata', { data: { quiz: generated[0], quizzes: generated } })
    body += event('done', {})
    if (selectedMode === 'delayed') await new Promise(resolve => setTimeout(resolve, 900))
    try { return await route.fulfill({ contentType: 'text/event-stream', body }) } catch { return }
  }
  if (request.method() === 'DELETE') {
    const id = decodeURIComponent(url.pathname.split('/').at(-1))
    session.quizzes = session.quizzes.filter(q => q.quiz_id !== id)
    return json({ ok: true })
  }
  return route.fulfill({ status: 404, json: { detail: 'Mock route missing' } })
})
const chat = page.locator('.chat-view')
const practice = page.locator('.practice-view')
const waitVisible = async locator => { await locator.waitFor({ state: 'visible' }) }
const nav = async name => page.getByRole('navigation', { name: '主导航' }).getByRole('button', { name, exact: true }).click()
const send = async text => { await chat.getByRole('textbox', { name: '消息输入框' }).fill(text); await chat.getByRole('button', { name: '发送消息' }).click() }
try {
  await page.addInitScript(() => localStorage.setItem('yunstack.access_token', 'test-token'))
  await page.goto(process.env.UI_BASE_URL || 'http://localhost:5173')
  await waitVisible(chat.getByText('普通知识问答', { exact: true }))
  assert.equal(await chat.locator('.question-card, .quiz-review, .inline-quiz').count(), 0)
  assert.ok(!(await chat.innerText()).includes('为什么选 B'))
  await chat.getByRole('button', { name: /作答结果已记录/ }).click()
  await waitVisible(practice.locator('.quiz-review'))
  assert.equal(await practice.locator('.question-card').count(), 1)
  assert.equal(await practice.locator('.answer-option.is-wrong').getAttribute('aria-pressed'), 'true')
  assert.equal(await practice.locator('.quiz-review table').count(), 1)
  assert.equal(await practice.locator('.quiz-review pre code').count(), 1)
  assert.equal(await practice.locator('.quiz-review').evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(255, 255, 255)')
  assert.equal(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight), true)
  assert.equal(await practice.locator('.practice-reader').evaluate(el => el.scrollHeight > el.clientHeight), true)
  await page.screenshot({ path: fileURLToPath(new URL('desktop-review.png', out)), fullPage: true })
  await practice.getByRole('button', { name: '未作答 1', exact: true }).click()
  await waitVisible(practice.getByText('练习 q2', { exact: false }))
  await practice.locator('.answer-option').first().click()
  await practice.getByRole('button', { name: '提交答案', exact: true }).click()
  await page.waitForTimeout(300)
  await waitVisible(practice.getByText('正确答案', { exact: true }))
  assert.equal(await practice.locator('.review-prose').count(), 1, 'duplicate explanation is collapsed')
  assert.match(await practice.locator('.review-answer').first().innerText(), /A/)
  await nav('学习助手')
  await send('出三道单选题')
  await waitVisible(practice.getByText('练习 q3', { exact: false }))
  assert.equal(await practice.locator('.question-number').count(), 5, 'duplicate singular quiz must not add a sixth entry')
  await practice.getByRole('button', { name: '下一题', exact: true }).click()
  await waitVisible(practice.getByText('练习 q4', { exact: false }))
  await practice.locator('.answer-option').nth(1).click()
  await nav('学习助手'); await nav('课程练习')
  assert.match(await practice.locator('.practice-question').innerText(), /q4/)
  assert.equal(await practice.locator('.answer-option').nth(1).getAttribute('aria-pressed'), 'true')
  await practice.locator('#topic').fill('Linux')
  await practice.getByRole('button', { name: '生成 1 道练习题', exact: true }).click()
  await waitVisible(practice.getByText('练习 from-form', { exact: false }))
  await nav('学习助手')
  mode = 'plain'
  await send('你好')
  await waitVisible(chat.getByText('普通回复，不应自动跳转。', { exact: true }))
  await page.waitForTimeout(200)
  assert.equal(await chat.isVisible(), true, 'practice-generated quizzes must not be detected as new chat quizzes')
  mode = 'fallback'
  await send('再出一道题')
  await waitVisible(practice.getByText('练习 fallback', { exact: false }))
  await nav('学习助手')
  mode = 'delayed'
  await send('慢速出题')
  await page.locator('.recent-session').filter({ hasText: '另一段对话' }).click()
  await waitVisible(chat.getByText('这是另一个会话的回答。', { exact: true }))
  await page.waitForTimeout(1100)
  assert.equal(await chat.isVisible(), true, 'late metadata must not change the new session view')
  assert.ok(!(await chat.innerText()).includes('练习 delayed'))
  await page.reload()
  await waitVisible(chat.getByText('普通知识问答', { exact: true }))
  assert.ok(!(await chat.innerText()).includes('为什么选 B'))
  await page.setViewportSize({ width: 390, height: 844 })
  await chat.getByRole('button', { name: /作答结果已记录/ }).first().click()
  await waitVisible(practice.locator('.quiz-review'))
  assert.equal(await practice.locator('.practice-form-card').isVisible(), false)
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true)
  assert.equal(await practice.locator('.practice-reader').evaluate(el => el.scrollHeight > el.clientHeight), true)
  await page.screenshot({ path: fileURLToPath(new URL('mobile-review.png', out)), fullPage: true })
  await page.getByRole('button', { name: '打开导航' }).click()
  await nav('学习助手')
  assert.equal(await page.locator('.sidebar').evaluate(el => el.classList.contains('sidebar-open')), false)
  latestMissing = true
  await page.reload()
  await waitVisible(chat.getByText('把难点交给我，', { exact: false }))
  assert.equal(await chat.locator('.restore-notice.is-error').count(), 0)
  await page.getByRole('button', { name: '打开导航' }).click()
  await nav('课程练习')
  await practice.locator('#topic').fill('新的练习')
  await practice.getByRole('button', { name: '生成 1 道练习题', exact: true }).click()
  await waitVisible(practice.getByText('练习 from-form', { exact: false }))
  await page.getByRole('button', { name: '打开导航' }).click()
  await page.getByRole('button', { name: /开启新对话/ }).click()
  await page.getByRole('button', { name: '打开导航' }).click()
  await nav('课程练习')
  await waitVisible(practice.getByText('下一组练习，由你开启', { exact: true }))
  assert.equal(await practice.locator('.question-card').count(), 0, 'new chat must reset even sessionless practice')
  await page.getByRole('button', { name: '打开导航' }).click()
  await nav('学习助手')
  mode = 'metadata'
  await send('新会话出题')
  await waitVisible(practice.getByText('练习 q3', { exact: false }))
  assert.equal(requests.at(-1).session_id, undefined, 'new conversations send no old session ID')
  assert.deepEqual(errors, [])
  console.log('PASS: restored conversation separation, Markdown, white review, internal scroll, grading/dedup, metadata auto-navigation, draft preservation, standalone sync, fallback navigation, old-stream isolation, mobile layout/navigation, 404 welcome, sessionless reset, first-session metadata navigation')
  console.log(`Screenshots: ${out.href}`)
} catch (error) { console.error('Browser errors:', errors, 'Requests:', requests); console.error(await page.locator('body').innerText()); await page.screenshot({ path: fileURLToPath(new URL('failure.png', out)) }); throw error } finally { await browser.close() }
