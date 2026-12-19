import { createRequire } from 'node:module'
import { createServer } from 'node:http'
import { join, delimiter } from 'node:path'
import { mkdir } from 'node:fs/promises'
import assert from 'node:assert/strict'

let chromium
for (const base of [process.cwd(), ...(process.env.PATH || '').split(delimiter)]) {
  try { ({ chromium } = createRequire(join(base, '__ui_resolver.cjs'))('playwright')); break } catch { /* Try the npm-exec runtime. */ }
}
assert.ok(chromium, 'Run with: npm exec --yes --package=playwright -- node tests/verify-ui.mjs')
const output = process.env.UI_ARTIFACT_DIR || 'C:/Users/ShengXia/.codex/visualizations/2026/12/15/01a27830-336e-7183-8c5c-96ca618093e3'
await mkdir(output, { recursive: true })
const requests = []
const interrupted = new Set()
let retries = 0
const timers = new Set()
const server = createServer(async (req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*')
  res.setHeader('Access-Control-Allow-Headers', '*')
  if (req.method === 'OPTIONS') { res.end(); return }
  let body = ''
  for await (const chunk of req) body += chunk
  const payload = JSON.parse(body)
  requests.push(payload)
  const message = payload.message
  res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' })
  const localTimers = []
  const send = (event, data) => res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`)
  const later = (fn, ms) => { const timer = setTimeout(fn, ms); localTimers.push(timer); timers.add(timer) }
  res.on('close', () => { interrupted.add(message); for (const timer of localTimers) { clearTimeout(timer); timers.delete(timer) } })
  send('session', { session_id: 'mock-session' })
  send('status', { stage: 'intent', state: 'completed', message: '已理解你的问题' })
  if (message === '渲染测试') {
    send('status', { stage: 'retrieval', state: 'running', message: '正在检索课程资料...' })
    later(() => {
      send('status', { stage: 'retrieval', state: 'completed', count: 5, message: '已检索到 5 条候选课件' })
      send('status', { stage: 'reading', state: 'completed', count: 3, message: '已读取 3 条课程资料' })
      send('status', { stage: 'answering', state: 'running', message: '正在生成回答...' })
      send('token', { text: '## 课件中的 LVS\n\n**LVS 是四层负载均衡方案。** 它将请求分发到后端服务器。\n\n- 根据规则分发请求\n- 提升服务可用性\n\n| 模式 | 特点 |\n| --- | --- |\n| NAT | 地址转换 |\n| DR | 直接路由 |\n\n```bash\nipvsadm -Ln\n```\n\n> 结合实际网络环境选择转发模式。' })
      send('sources', { sources: { '负载均衡课件': 'LVS 集群与转发模式' } })
      send('status', { stage: 'answering', state: 'completed', message: '回答已生成' })
      send('done', {})
      // Deliberately keep the connection open: done must release the UI immediately.
      later(() => res.end(), 5000)
    }, 500)
  } else if (message === '判题测试') {
    send('grade', { data: { quiz_id: 'q1', correct: true } })
    send('token', { text: '答对了。' }); send('done', {}); res.end()
  } else if (message === '中断测试' && retries++ === 0) {
    send('token', { text: '这里是已经收到的部分正文。' })
    later(() => res.destroy(), 500)
  } else if (message === '中断测试') {
    send('token', { text: '重试后回复成功。' }); send('done', {}); res.end()
  } else if (message === '停止测试') {
    send('token', { text: '停止前收到的内容。' })
    later(() => send('token', { text: '这段不应在停止后出现。' }), 2000)
  } else if (message === '长回复测试') {
    send('token', { text: Array.from({ length: 65 }, (_, i) => `第 ${i + 1} 个知识点：理解负载均衡的基本工作方式。`).join('\n\n') })
    for (let i = 1; i <= 10; i++) later(() => send('token', { text: `\n\n新增内容 ${i}。` }), i * 300)
  } else if (message === '等待测试') {
    // No progress or tokens until the user chooses to stop.
  } else if (message === '没有题目') {
    send('token', { text: '当前没有待答的题，先让我出一道题吧。' }); send('done', {}); res.end()
  } else {
    send('token', { text: '已收到新问题。' }); send('done', {}); res.end()
  }
})
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
const mockUrl = `http://127.0.0.1:${server.address().port}/api/chat`
const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 })
const pageErrors = []
page.on('pageerror', error => pageErrors.push(error.message))
await page.addInitScript(() => localStorage.setItem('yunstack.access_token', 'test-token'))
await page.route('**/api/auth/me', route => route.fulfill({
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify({ user: { user_id: 'test-user', username: 'tester', display_name: '测试用户' } }),
}))
await page.route('**/api/chat', route => route.continue({ url: mockUrl }))
const input = page.getByRole('textbox', { name: '消息输入框' })
const settled = () => page.getByRole('button', { name: '发送消息', exact: true }).waitFor({ state: 'visible' })
const send = async text => { await input.fill(text); await page.getByRole('button', { name: '发送消息', exact: true }).click() }
const fresh = () => page.getByRole('button', { name: /开启新对话/ }).click()
try {
  await page.goto(process.env.UI_BASE_URL || 'http://localhost:5173')
  await input.waitFor()
  assert.equal(await page.getByText('学习助手在线', { exact: true }).count(), 0)
  await send('渲染测试')
  await page.getByRole('status').getByText('正在检索相关课件…', { exact: true }).waitFor()
  assert.equal(await page.locator('.response-progress[open]').count(), 0)
  await settled()
  assert.equal(await page.locator('.response-progress[open]').count(), 0)
  assert.equal(await page.locator('.assistant-bubble h2').last().textContent(), '课件中的 LVS')
  assert.equal(await page.locator('.assistant-bubble table').count(), 1)
  assert.match(await page.locator('.assistant-bubble pre').textContent(), /ipvsadm/)
  await page.screenshot({ path: join(output, 'chat-status-desktop.png'), fullPage: true })
  await page.locator('.response-progress summary').click()
  await page.getByText('已检索 5 条候选片段', { exact: true }).waitFor()
  await page.getByText('已读取 3 条相关片段', { exact: true }).waitFor()
  await page.locator('.response-progress summary').click()
  console.log('PASS current-stage display, auto-collapse, truthful counts, Markdown, done without EOF')

  await fresh(); await send('判题测试'); await settled()
  await page.locator('.grade-verdict').waitFor()
  assert.equal(await page.getByText('答对了。', { exact: true }).count(), 0)
  assert.equal(await page.locator('.grade-verdict').count(), 1)
  assert.equal(await page.locator('.response-progress').count(), 0)
  console.log('PASS one grade card and no redundant simple-response status')

  await fresh(); await send('中断测试')
  await page.locator('.response-notice.is-error').waitFor()
  assert.match(await page.locator('.conversation').textContent(), /已经收到的部分正文/)
  await page.getByRole('button', { name: '重新生成', exact: true }).click()
  await settled(); await page.getByText('重试后回复成功。', { exact: true }).waitFor()
  assert.equal(await page.locator('.message-row.user').count(), 1)
  console.log('PASS disconnect preserves partial text and retry replaces only the failed response')

  await fresh(); await send('停止测试')
  await page.getByText('停止前收到的内容。', { exact: true }).waitFor()
  await input.fill('保留这条草稿')
  await page.getByRole('button', { name: '停止生成', exact: true }).click()
  await page.locator('.response-notice.is-stopped').waitFor()
  assert.equal(await input.inputValue(), '保留这条草稿')
  assert.equal(await page.getByText('这段不应在停止后出现。', { exact: true }).count(), 0)
  await page.waitForTimeout(150)
  assert.ok(interrupted.has('停止测试'))
  console.log('PASS user stop aborts actual connection, keeps partial output and next-question draft')

  await fresh(); await send('长回复测试')
  await page.getByText(/第 65 个知识点/).waitFor()
  await page.locator('.chat-scroll').evaluate(box => { box.scrollTop = 0; box.dispatchEvent(new Event('scroll')) })
  await page.getByRole('button', { name: '有新回复', exact: true }).waitFor()
  assert.ok(await page.locator('.chat-scroll').evaluate(box => box.scrollTop) < 10)
  const buttonBox = await page.locator('.jump-latest').boundingBox()
  const scrollBox = await page.locator('.chat-scroll').boundingBox()
  const composerBox = await page.locator('.composer').boundingBox()
  assert.ok(buttonBox.y >= scrollBox.y + scrollBox.height)
  assert.ok(buttonBox.y + buttonBox.height <= composerBox.y)
  await page.getByRole('button', { name: '有新回复', exact: true }).click()
  assert.ok(await page.locator('.chat-scroll').evaluate(box => box.scrollHeight - box.scrollTop - box.clientHeight) < 5)
  await page.getByRole('button', { name: '停止生成', exact: true }).click(); await settled()
  console.log('PASS manual scroll is respected, new-reply indicator and unobstructed footer jump')

  await fresh(); await send('没有题目'); await settled()
  await page.getByRole('button', { name: '出一道题', exact: true }).click(); await settled()
  assert.equal(requests.at(-1).message, '请出一道云计算基础的单选题')
  console.log('PASS empty-quiz recovery action')

  await page.reload(); await input.waitFor()
  assert.equal(await page.locator('.message-row.user').count(), 0)
  await send('刷新后新问题'); await settled()
  assert.equal(requests.at(-1).session_id, undefined)
  console.log('PASS refresh clears messages and session id')

  await fresh(); await send('渲染测试'); await settled()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.waitForFunction(() => document.querySelector('.sidebar').getBoundingClientRect().right <= 0)
  await page.screenshot({ path: join(output, 'chat-status-mobile.png'), fullPage: true })
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
  assert.ok(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight))
  console.log('PASS mobile layout and independent message scrolling')

  await page.setViewportSize({ width: 1440, height: 1000 })
  await fresh(); await page.clock.install(); await send('等待测试')
  await page.locator('.response-progress.is-streaming').waitFor()
  await page.clock.fastForward(16000)
  await page.getByText('响应较慢，可以继续等待或停止', { exact: true }).waitFor()
  await page.screenshot({ path: join(output, 'chat-status-waiting.png'), fullPage: true })
  await page.getByRole('button', { name: '停止生成', exact: true }).click(); await settled()
  await page.clock.resume()
  console.log('PASS slow response is advisory, not a fabricated error or percentage')
  assert.deepEqual(pageErrors, [])
  console.log('UI checks passed; screenshots:', output)
} finally {
  await browser.close()
  for (const timer of timers) clearTimeout(timer)
  server.closeAllConnections()
  await new Promise(resolve => server.close(resolve))
}
