import { Check, ChevronRight, CircleAlert, Info, LoaderCircle, Minus } from 'lucide-react'
import { currentProgress, hasDetailedProgress, progressText, type ChatLine } from '../lib/chat-state'

type Props = { line: ChatLine; slow: boolean }

export default function ResponseProgress({ line, slow }: Props) {
  const streaming = line.status === 'streaming'
  const steps = line.progress || []
  if (!streaming && (!steps.length || (line.status === 'done' && !hasDetailedProgress(line)))) return null

  const label = streaming ? currentProgress(line)
    : line.status === 'stopped' ? '处理过程 · 已停止'
    : line.status === 'error' ? '处理过程 · 未完成'
    : '处理过程 · 已完成'
  const retrievalStep = [...steps].reverse().find(step => step.stage === 'retrieval' && step.state === 'completed')
  const retrievalMode = retrievalStep?.retrieval_mode
  const retrievalNotice = retrievalStep?.notice || (retrievalMode === 'hybrid'
    ? '当前使用 BM25 + 向量检索，并通过 RRF 融合排序。'
    : retrievalMode === 'bm25'
      ? '当前使用 BM25 关键词检索；如需语义检索，请配置 Embedding 并重建向量索引。'
      : '')

  return <>
    {retrievalStep && retrievalMode && <div className={`retrieval-notice ${retrievalMode === 'bm25' ? 'is-bm25' : 'is-hybrid'}`} role="status">
      {retrievalMode === 'bm25' ? <Info size={15} aria-hidden="true" /> : <Check size={15} aria-hidden="true" />}
      <div>
        <strong>检索模式：{retrievalMode === 'hybrid' ? 'BM25 + 向量混合检索' : 'BM25 关键词检索'}</strong>
        {retrievalNotice && <span>{retrievalNotice}</span>}
      </div>
    </div>}
    <details className={`response-progress ${streaming ? 'is-streaming' : 'is-settled'}`}
    key={streaming ? 'active' : 'settled'}>
    <summary>
      {streaming && <LoaderCircle className="response-spinner" size={14} aria-hidden="true" />}
      <span role={streaming ? 'status' : undefined}>{label}</span>
      {streaming && slow && <span className="response-slow">响应较慢，可以继续等待或停止</span>}
      <ChevronRight className="progress-chevron" size={13} aria-hidden="true" />
    </summary>
    <ol className="progress-steps">
      {!steps.length && <li>请求已发送，正在等待服务响应</li>}
      {steps.filter(step => !(streaming && step.state === 'running')).map(step => {
        const interrupted = !streaming && step.state === 'running'
        const Icon = interrupted ? Minus : step.state === 'completed' ? Check
          : step.state === 'failed' ? CircleAlert : LoaderCircle
        return <li className={`progress-step ${interrupted ? 'interrupted' : step.state}`} key={step.stage}>
          <Icon size={13} className={streaming && step.state === 'running' ? 'response-spinner' : ''} aria-hidden="true" />
          <span>{interrupted ? '该阶段未完成' : progressText(step)}</span>
        </li>
      })}
    </ol>
    </details>
  </>
}
