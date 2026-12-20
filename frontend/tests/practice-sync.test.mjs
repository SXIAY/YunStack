import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import ts from 'typescript'

const root = new URL('../src/', import.meta.url)
const practice = await readFile(new URL('components/PracticePage.tsx', root), 'utf8')
const app = await readFile(new URL('App.tsx', root), 'utf8')
const apiSource = await readFile(new URL('lib/api.ts', root), 'utf8')
const source = await readFile(new URL('lib/quiz-state.ts', root), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } })
const { mergeQuizzes } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)

// Execute the page's actual synchronization effect with controlled network timing.
const start = practice.indexOf('    // This page stays mounted while hidden. Reload')
const end = practice.indexOf('  // Do not depend on entryQuizzes:', start)
assert.ok(start > 0 && end > start)
const runEffect = new Function('active', 'agentGenerating', 'api', 'revision', 'quizzesRef', 'deletedQuizIds', 'mergeQuizzes', 'commitQuizzes', 'setRestoring', 'setError', practice.slice(start, end))
const question = id => ({ quiz_id: id, question: id, question_type: 'single_choice', status: 'unanswered' })
const flush = () => new Promise(resolve => setImmediate(resolve))
function setup(initial = []) {
  const revision = { current: 0 }
  const quizzesRef = { current: initial }
  const deletedQuizIds = { current: new Set() }
  const requests = []
  const errors = []
  let loading = false
  const api = { getPracticeQuizzes(signal) { return new Promise((resolve, reject) => requests.push({ signal, resolve, reject })) } }
  const commit = next => { revision.current++; quizzesRef.current = next }
  return {
    requests, errors, revision, quizzesRef, deletedQuizIds, commit,
    get loading() { return loading },
    run(active = true, generating = false) {
      return runEffect(active, generating, api, revision, quizzesRef, deletedQuizIds, mergeQuizzes, commit, value => { loading = value }, error => errors.push(error))
    },
  }
}

test('practice refreshes on entry, generation completion and practice-link navigation, without cache', () => {
  assert.match(practice, /\}, \[active, agentGenerating, focus.token\]\)/)
  assert.match(apiSource, /getPracticeQuizzes: .*cache: 'no-store', signal/)
  assert.match(app, /const handleChatQuizzesChanged = useCallback/)
  assert.match(app, /onQuizzesChanged=\{handleChatQuizzesChanged\}/)
  const incomingEffect = practice.slice(practice.indexOf('    if (!entryQuizzes.length)'), practice.indexOf('  async function generateQuiz'))
  assert.doesNotMatch(incomingEffect, /commitQuizzes\(|onQuizzesUpdated\(/)
})

test('hidden/generating page waits; each re-entry requests a fresh list', async () => {
  const h = setup()
  h.run(false); h.run(true, true)
  assert.equal(h.requests.length, 0)
  const cleanup = h.run()
  h.requests[0].resolve({ quizzes: [question('first')] })
  await flush()
  cleanup()
  h.run(false)
  h.run()
  h.requests[1].resolve({ quizzes: [question('first'), question('new')] })
  await flush()
  assert.deepEqual(h.quizzesRef.current.map(q => q.quiz_id), ['first', 'new'])
  assert.equal(h.loading, false)
})

test('late snapshots preserve newly generated and graded questions and cannot resurrect deletions', async () => {
  const h = setup([question('old')])
  h.run()
  h.deletedQuizIds.current.add('old')
  h.commit([{ ...question('new'), status: 'answered_correct', correct: true, student_answer: 'B' }])
  h.requests[0].resolve({ quizzes: [question('old'), question('new'), question('server-only')] })
  await flush()
  assert.equal(h.quizzesRef.current.some(q => q.quiz_id === 'old'), false)
  assert.equal(h.quizzesRef.current.find(q => q.quiz_id === 'new').correct, true)
  assert.equal(h.quizzesRef.current.some(q => q.quiz_id === 'server-only'), true)
})

test('superseded requests cannot overwrite the current list or surface cancellation errors', async () => {
  const h = setup()
  const cleanup = h.run()
  cleanup()
  assert.equal(h.requests[0].signal.aborted, true)
  h.run()
  h.requests[1].resolve({ quizzes: [question('latest')] })
  await flush()
  h.requests[0].resolve({ quizzes: [question('stale')] })
  await flush()
  assert.deepEqual(h.quizzesRef.current.map(q => q.quiz_id), ['latest'])
  const cancel = h.run()
  cancel()
  h.requests[2].reject(new Error('aborted'))
  await flush()
  assert.deepEqual(h.errors, [])
})
