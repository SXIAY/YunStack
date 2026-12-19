import { useEffect, useState } from 'react'
import { Check, LoaderCircle, X } from 'lucide-react'
import { api, type EmbeddingSettings, type ModelSettings } from '../lib/api'
import {
  defaultEmbeddingSettings,
  defaultModelSettings,
  frontendRuntime,
  mergeEmbeddingSettings,
  mergeModelSettings,
} from '../lib/modelDefaults'

type Props = { onClose: () => void }
type SettingsTab = 'chat' | 'embedding'

export default function ModelSettingsModal({ onClose }: Props) {
  const [activeTab, setActiveTab] = useState<SettingsTab>('chat')
  const [settings, setSettings] = useState<ModelSettings>(defaultModelSettings)
  const [apiKey, setApiKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const [embedding, setEmbedding] = useState<EmbeddingSettings>(defaultEmbeddingSettings)
  const [embeddingApiKey, setEmbeddingApiKey] = useState('')
  const [embeddingBusy, setEmbeddingBusy] = useState(false)
  const [embeddingMessage, setEmbeddingMessage] = useState('')
  const [embeddingError, setEmbeddingError] = useState('')

  useEffect(() => {
    void Promise.all([api.getModelSettings(), api.getEmbeddingSettings()])
      .then(([modelSettings, embeddingSettings]) => {
        // 后端返回值优先；只有字段为空时才使用当前前端运行环境的兜底值。
        setSettings(mergeModelSettings(modelSettings))
        setEmbedding(mergeEmbeddingSettings(embeddingSettings))
      })
      .catch(e => setError(e instanceof Error ? e.message : '设置读取失败'))
  }, [])

  async function saveAndTest() {
    setBusy(true); setMessage(''); setError('')
    try {
      const saved = await api.saveModelSettings({ ...settings, api_key: apiKey })
      setSettings(current => ({ ...current, has_api_key: saved.has_api_key }))
      setApiKey('')
      setMessage('聊天模型设置已保存，正在测试连接…')
      const result = await api.testModelSettings()
      if (!result.reply?.trim()) {
        throw new Error('中转返回了空内容，不能判定为模型测试成功。')
      }
      setMessage(`聊天模型连接成功：${result.reply}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存或测试聊天模型失败')
    } finally { setBusy(false) }
  }

  async function saveEmbedding() {
    setEmbeddingBusy(true); setEmbeddingMessage(''); setEmbeddingError('')
    try {
      const saved = await api.saveEmbeddingSettings({
        ...embedding,
        openrouter_api_key: embeddingApiKey,
      })
      setEmbedding(mergeEmbeddingSettings(saved))
      setEmbeddingApiKey('')
      setEmbeddingMessage('Embedding 设置已保存；请测试连接并确认向量索引与当前模型一致。')
    } catch (e) {
      setEmbeddingError(e instanceof Error ? e.message : '保存 Embedding 设置失败')
    } finally { setEmbeddingBusy(false) }
  }

  async function testEmbedding() {
    setEmbeddingBusy(true); setEmbeddingMessage(''); setEmbeddingError('')
    try {
      const result = await api.testEmbeddingSettings()
      setEmbeddingMessage(`Embedding 测试成功：${result.model}，向量维度 ${result.dimension ?? '未知'}。`)
    } catch (e) {
      setEmbeddingError(e instanceof Error ? e.message : 'Embedding 测试失败')
    } finally { setEmbeddingBusy(false) }
  }

  const retrievalLabel = embedding.retrieval_mode === 'hybrid'
    ? 'BM25 + 向量混合检索'
    : 'BM25 关键词检索'
  const embeddingReady = embedding.vector_enabled && embedding.retrieval_mode === 'hybrid'
  const embeddingCanSave = embedding.provider === 'local'
    ? Boolean(embedding.local_model_path.trim())
    : Boolean(embedding.openrouter_url.trim() && embedding.openrouter_model.trim())

  return <div className="settings-overlay" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
    <section className="settings-dialog" role="dialog" aria-modal="true" aria-labelledby="model-settings-title">
      <header className="settings-header"><div><span className="settings-eyebrow">连接配置</span><h2 id="model-settings-title">模型与检索设置</h2></div><button className="icon-button" onClick={onClose} aria-label="关闭"><X size={19} /></button></header>

      <div className="settings-runtime-notice" role="status">
        当前前端环境：<strong>{frontendRuntime === 'vercel' ? 'Vercel 线上' : '本地开发/桌面版'}</strong>。
        默认聊天地址：<code>{settings.base_url}</code>
      </div>

      <div className="settings-tabs" role="tablist" aria-label="模型配置类型">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'chat'}
          aria-controls="chat-model-panel"
          id="chat-model-tab"
          className={`settings-tab ${activeTab === 'chat' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('chat')}
        >
          <span className="settings-tab-title">聊天模型</span>
          <span className="settings-tab-description">意图识别、问答与出题</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'embedding'}
          aria-controls="embedding-panel"
          id="embedding-tab"
          className={`settings-tab ${activeTab === 'embedding' ? 'is-active' : ''}`}
          onClick={() => setActiveTab('embedding')}
        >
          <span className="settings-tab-title">Embedding</span>
          <span className="settings-tab-description">向量生成与检索</span>
        </button>
      </div>

      {activeTab === 'chat' && <section id="chat-model-panel" className="settings-section settings-tab-panel" role="tabpanel" aria-labelledby="chat-model-tab">
        <h3 id="chat-model-title">聊天模型</h3>
        <p className="settings-description">这里配置负责意图识别、课程回答和普通聊天的模型。Embedding 配置在下面单独管理，不会修改聊天模型。</p>
        <label className="settings-field">中转地址
          <input value={settings.base_url} onChange={e => setSettings({ ...settings, base_url: e.target.value })} placeholder="https://api.example.com/v1" autoComplete="url" />
        </label>
        <label className="settings-field">模型名称
          <input value={settings.model} onChange={e => setSettings({ ...settings, model: e.target.value })} placeholder="例如 nvidia/nemotron-3.5-super-vl:free" autoComplete="off" />
        </label>
        <label className="settings-field">API Key <span className="settings-hint">{settings.has_api_key ? '已配置；留空则保留原密钥' : '密钥只发送到本地后端，不会回显'}</span>
          <input type="password" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder={settings.has_api_key ? '留空以继续使用当前密钥' : '输入聊天模型 API Key'} autoComplete="new-password" />
        </label>
        <label className="settings-field">接口协议
          <select value={settings.api_mode} onChange={e => setSettings({ ...settings, api_mode: e.target.value as ModelSettings['api_mode'] })}>
            <option value="auto">自动（推荐，先 Responses，失败时回退）</option>
            <option value="responses">Responses API</option>
            <option value="chat_completions">Chat Completions API</option>
          </select>
        </label>
        <div className="settings-actions"><button className="settings-save" onClick={saveAndTest} disabled={busy || !settings.base_url || !settings.model}>{busy && <LoaderCircle className="spin" size={15} />}{busy ? '处理中…' : '保存并测试聊天模型'}</button></div>
        {message && <div className="settings-result success"><Check size={15} />{message}</div>}
        {error && <div className="settings-result failure">{error}</div>}
        <div className="settings-note">本地默认使用 Air Outer（Responses）；Vercel 默认使用 OpenRouter（Chat Completions）。聊天模型设置仅保存在当前后端进程中；重启后会恢复后端 .env 默认配置。</div>
      </section>}

      {activeTab === 'embedding' && <section id="embedding-panel" className="settings-section embedding-settings settings-tab-panel" role="tabpanel" aria-labelledby="embedding-tab">
        <h3 id="embedding-title">Embedding 与向量检索</h3>
        <p className="settings-description">Embedding 只负责把问题和课件转换成向量，用于语义检索；它和上面的聊天模型是两套独立配置。</p>
        <label className="settings-field">Embedding 来源
          <select value={embedding.provider} onChange={e => setEmbedding({ ...embedding, provider: e.target.value as EmbeddingSettings['provider'] })}>
            <option value="local">本地 Embedding 模型（不消耗 API 额度）</option>
            <option value="openrouter">OpenRouter Embedding API（需要额度/网络）</option>
          </select>
        </label>

        {embedding.provider === 'local' ? <>
          <label className="settings-field">本地模型路径 <span className="settings-hint">可使用相对应用根目录的路径</span>
            <input value={embedding.local_model_path} onChange={e => setEmbedding({ ...embedding, local_model_path: e.target.value })} placeholder="embed_model" autoComplete="off" />
          </label>
          <div className="settings-grid">
            <label className="settings-field">运行设备
              <select value={embedding.local_device} onChange={e => setEmbedding({ ...embedding, local_device: e.target.value })}>
                <option value="auto">自动选择</option><option value="cpu">CPU</option><option value="cuda">CUDA</option>
              </select>
            </label>
            <label className="settings-field">批次大小
              <input type="number" min="1" max="256" value={embedding.local_batch_size} onChange={e => setEmbedding({ ...embedding, local_batch_size: Number(e.target.value) || 1 })} />
            </label>
          </div>
        </> : <>
          <label className="settings-field">OpenRouter Embedding 地址
            <input value={embedding.openrouter_url} onChange={e => setEmbedding({ ...embedding, openrouter_url: e.target.value })} placeholder="https://openrouter.ai/api/v1" autoComplete="url" />
          </label>
          <label className="settings-field">Embedding 模型
            <input value={embedding.openrouter_model} onChange={e => setEmbedding({ ...embedding, openrouter_model: e.target.value })} placeholder="例如 nvidia/nemotron-3.5-embed-1b:free" autoComplete="off" />
          </label>
          <label className="settings-field">Embedding API Key <span className="settings-hint">{embedding.has_api_key ? '已配置；留空则保留原密钥' : '只发送到后端，不会回显到页面'}</span>
            <input type="password" value={embeddingApiKey} onChange={e => setEmbeddingApiKey(e.target.value)} placeholder={embedding.has_api_key ? '留空以继续使用当前密钥' : '输入 Embedding 专用 API Key'} autoComplete="new-password" />
          </label>
        </>}

        <div className={`embedding-status ${embeddingReady ? 'is-ready' : 'is-fallback'}`} role="status">
          <strong>{embeddingReady ? '✓ 向量检索已启用' : '当前使用 BM25 关键词检索'}</strong>
          <span>当前检索模式：{retrievalLabel}</span>
          <span>{embedding.index_status?.message || embedding.notice || (embeddingReady ? 'BM25 与向量检索将通过 RRF 融合排序。' : '如需语义检索，请配置 Embedding 并重建向量索引。')}</span>
        </div>
        {embedding.local_model_exists === false && embedding.provider === 'local' && <div className="settings-result failure">未找到本地 Embedding 模型目录，请检查模型路径。</div>}
        {embeddingMessage && <div className="settings-result success"><Check size={15} />{embeddingMessage}</div>}
        {embeddingError && <div className="settings-result failure">{embeddingError}</div>}
        <div className="settings-actions embedding-actions">
          <button className="settings-secondary" onClick={testEmbedding} disabled={embeddingBusy}>{embeddingBusy && <LoaderCircle className="spin" size={15} />}测试 Embedding</button>
          <button className="settings-save" onClick={saveEmbedding} disabled={embeddingBusy || !embeddingCanSave}>{embeddingBusy && <LoaderCircle className="spin" size={15} />}保存 Embedding 设置</button>
        </div>
        <div className="settings-note">切换 provider 后，必须使用同一 provider 重新生成并导入课件向量；否则系统会自动退回 BM25。设置只保存到当前后端进程，重启后恢复 .env 默认值。</div>
      </section>}

      <footer className="settings-actions settings-footer"><button className="settings-cancel" onClick={onClose} disabled={busy || embeddingBusy}>关闭</button></footer>
    </section>
  </div>
}
