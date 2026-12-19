import type { EmbeddingSettings, ModelSettings } from './api'

/**
 * 前端只负责提供首次打开设置页时的兜底值；真正生效的配置仍以
 * 后端 /api/settings/model 和 /api/settings/embedding 返回值为准。
 */
export type FrontendRuntime = 'local' | 'vercel'

function detectRuntime(): FrontendRuntime {
  const configured = (import.meta.env.VITE_DEPLOY_TARGET || '').trim().toLowerCase()
  if (configured === 'vercel' || configured === 'local') return configured

  if (typeof window !== 'undefined') {
    const hostname = window.location.hostname.toLowerCase()
    if (hostname === 'vercel.app' || hostname.endsWith('.vercel.app')) return 'vercel'
  }

  return 'local'
}

export const frontendRuntime = detectRuntime()
export const isVercelFrontend = frontendRuntime === 'vercel'

export const defaultModelSettings: ModelSettings = isVercelFrontend
  ? {
      base_url: 'https://openrouter.ai/api/v1',
      model: 'nvidia/nemotron-3.5-super-vl:free',
      api_mode: 'chat_completions',
      has_api_key: false,
    }
  : {
      base_url: 'https://ps.air-outer.com/v1',
      model: 'deepseek-v4.1-flash',
      api_mode: 'responses',
      has_api_key: false,
    }

export const defaultEmbeddingSettings: EmbeddingSettings = isVercelFrontend
  ? {
      provider: 'openrouter',
      openrouter_url: 'https://openrouter.ai/api/v1',
      openrouter_model: 'nvidia/nemotron-3.5-embed-1b:free',
      has_api_key: false,
      local_model_path: 'embed_model',
      local_device: 'auto',
      local_batch_size: 16,
      vector_enabled: false,
      retrieval_mode: 'bm25',
    }
  : {
      provider: 'local',
      openrouter_url: 'https://openrouter.ai/api/v1',
      openrouter_model: 'nvidia/nemotron-3.5-embed-1b:free',
      has_api_key: false,
      local_model_path: 'embed_model',
      local_device: 'auto',
      local_batch_size: 16,
      vector_enabled: false,
      retrieval_mode: 'bm25',
    }

export function mergeModelSettings(value: ModelSettings): ModelSettings {
  return {
    ...defaultModelSettings,
    ...value,
    base_url: value.base_url?.trim() || defaultModelSettings.base_url,
    model: value.model?.trim() || defaultModelSettings.model,
    api_mode: value.api_mode || defaultModelSettings.api_mode,
    has_api_key: Boolean(value.has_api_key),
  }
}

export function mergeEmbeddingSettings(value: EmbeddingSettings): EmbeddingSettings {
  return {
    ...defaultEmbeddingSettings,
    ...value,
    provider: value.provider || defaultEmbeddingSettings.provider,
    openrouter_url: value.openrouter_url?.trim() || defaultEmbeddingSettings.openrouter_url,
    openrouter_model: value.openrouter_model?.trim() || defaultEmbeddingSettings.openrouter_model,
    local_model_path: value.local_model_path?.trim() || defaultEmbeddingSettings.local_model_path,
    local_device: value.local_device || defaultEmbeddingSettings.local_device,
    local_batch_size: value.local_batch_size || defaultEmbeddingSettings.local_batch_size,
    has_api_key: Boolean(value.has_api_key),
  }
}
