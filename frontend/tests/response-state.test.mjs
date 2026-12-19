import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import ts from 'typescript'

async function loadTypescript(path) {
  const source = await readFile(new URL(path, import.meta.url), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } })
  return import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)
}
const { progressText, currentProgress, hasDetailedProgress, gradeExplanation } = await loadTypescript('../src/lib/chat-state.ts')
const { api } = await loadTypescript('../src/lib/api.ts')
const encode = new TextEncoder()
const event = (name, data) => `event: ${name}\r\ndata: ${JSON.stringify(data)}\r\n\r\n`

async function withFetch(mock, action) {
  const original = globalThis.fetch
  globalThis.fetch = mock
  try { await action() } finally { globalThis.fetch = original }
}

test('labels reflect real operations and use snippet counts, not file counts', () => {
  assert.equal(progressText({ stage: 'intent', state: 'completed', message: '已理解你的问题' }), '请求已处理')
  assert.equal(progressText({ stage: 'retrieval', state: 'completed', count: 5 }), '已检索 5 条候选片段')
  assert.equal(progressText({ stage: 'reading', state: 'completed', count: 3 }), '已读取 3 条相关片段')
  assert.equal(progressText({ stage: 'custom', state: 'running', message: '真实任务' }), '真实任务')
})
test('simple replies hide completed steps; retrieval replies offer collapsed details', () => {
  assert.equal(hasDetailedProgress({ progress: [{ stage: 'intent' }, { stage: 'answering' }] }), false)
  assert.equal(hasDetailedProgress({ progress: [{ stage: 'retrieval' }] }), true)
  assert.equal(currentProgress({ content: '已收到正文' }), '正在生成回答…')
  assert.equal(currentProgress({ progress: [{ stage: 'reading', state: 'running' }] }), '正在读取相关资料…')
})
test('remove duplicate verdicts without losing explanations', () => {
  for (const text of ['答对了。', '回答正确！', '✓ 答对了，做得好！']) assert.equal(gradeExplanation(text), '')
  assert.equal(gradeExplanation('答对了。\n\n因为请求被分发到不同节点。'), '因为请求被分发到不同节点。')
  assert.equal(gradeExplanation('这次没答对，错题讲评暂时不可用，请稍后再试。'), '这次没答对，错题讲评暂时不可用，请稍后再试。')
})
test('SSE parses split UTF-8 and CRLF and cancels when done arrives without EOF', async () => {
  const text = event('session', { session_id: 'new-session' }) + event('token', { text: '中文 **正文**' }) + event('done', {})
  const bytes = encode.encode(text)
  let cancelled = false
  const stream = new ReadableStream({ start(controller) { for (let i = 0; i < bytes.length; i += 2) controller.enqueue(bytes.slice(i, i + 2)) }, cancel() { cancelled = true } })
  const received = []
  await withFetch(async () => new Response(stream), async () => {
    await api.streamChat('问题', undefined, value => received.push(value))
  })
  assert.deepEqual(received.map(value => value.event), ['session', 'token', 'done'])
  assert.equal(received[1].text, '中文 **正文**')
  assert.equal(cancelled, true)
})
test('early EOF is an error, not a successful answer', async () => {
  await withFetch(async () => new Response(event('token', { text: '保留部分正文' })), async () => {
    const received = []
    await assert.rejects(api.streamChat('问题', undefined, value => received.push(value)), /连接提前结束/)
    assert.equal(received[0].text, '保留部分正文')
  })
})
test('backend errors and malformed status events are surfaced', async () => {
  for (const [body, expected] of [[event('error', { message: '服务暂时不可用' }), /服务暂时不可用/], [event('status', { stage: 'reading', state: 'invalid', message: '错误' }), /无效的运行状态/]]) {
    await withFetch(async () => new Response(body), async () => { await assert.rejects(api.streamChat('问题', undefined, () => {}), expected) })
  }
})
test('AbortSignal reaches fetch and user cancellation rejects immediately', async () => {
  const controller = new AbortController()
  await withFetch(async (_, options) => {
    assert.equal(options.signal, controller.signal)
    return new Promise((_, reject) => options.signal.addEventListener('abort', () => reject(new DOMException('Stopped', 'AbortError')), { once: true }))
  }, async () => {
    const result = api.streamChat('问题', undefined, () => {}, controller.signal)
    controller.abort()
    await assert.rejects(result, { name: 'AbortError' })
  })
})
