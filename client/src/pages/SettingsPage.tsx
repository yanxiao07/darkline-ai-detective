/**
 * 设置页 — LLM 配置 + 线人角色自定义
 * 支持下拉选择服务商/模型 + 预设线人角色
 */
import { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../services/api'
import { getBgmPreference, setBgmPreference, fetchCustomTracks, getVolumes, setVolume, getEnvEnabled, setEnvEnabled, type BgmPreference, type CustomTrack } from '../services/audioManager'
import { Icons } from '../components/ui/icons'

const BGM_OPTIONS: { key: BgmPreference; label: string; desc: string }[] = [
  { key: 'scene', label: '暗线 · 缓慢悬疑', desc: '原创缓慢和弦、柔和音符与空间回响；跨页面连续播放，适合长时间阅读' },
  { key: 'horror', label: '阴森谜案', desc: '低回的恐怖氛围循环，适合深夜调查（CC BY 3.0, OpenGameArt）' },
  { key: 'dark', label: '深夜惊悚', desc: '压抑的黑暗环境音，逼近真相时的沉浸之选（CC0, OpenGameArt）' },
  { key: 'investigations', label: '悬疑调查', desc: 'Kevin MacLeod "Investigations"，紧张的悬疑调查曲' },
  { key: 'thinking', label: '沉思推演', desc: 'Kevin MacLeod "Thinking Music"，适合安静梳理线索' },
  { key: 'off', label: '关闭背景音乐', desc: '不播放音乐，界面与取证音效保持可用' },
]

type CompatibilityMode = 'auto' | 'modern' | 'legacy'
type LLM = {
  api_key: string;
  base_url: string;
  model: string;
  temperature: number | null;
  max_tokens: number;
  compatibility_mode: CompatibilityMode;
  extra_body: Record<string, unknown>;
}
type Informant = { name: string; personality: string; reliability: number }
type ImageLLM = { enabled: boolean; api_key: string; base_url: string; model: string; size: string }
type Pexels = { enabled: boolean; api_key: string }

const PROVIDERS: Record<string, { base_url: string; models: string[] }> = {
  deepseek: {
    base_url: 'https://api.deepseek.com/v1',
    models: ['deepseek-chat', 'deepseek-reasoner', 'deepseek-v4-pro', 'deepseek-v4-flash', 'deepseek-v3-0324'],
  },
  openai: {
    base_url: 'https://api.openai.com/v1',
    models: ['gpt-4o', 'gpt-4o-mini', 'gpt-4.1', 'gpt-4.1-mini', 'o3', 'o4-mini'],
  },
  siliconflow: {
    base_url: 'https://api.siliconflow.cn/v1',
    models: ['deepseek-ai/DeepSeek-V3', 'deepseek-ai/DeepSeek-R1', 'Qwen/Qwen3-235B-A22B', 'Pro/Zhipu/GLM-4', 'Pro/THUDM/GLM-4-9B'],
  },
  moonshot: {
    base_url: 'https://api.moonshot.cn/v1',
    models: ['moonshot-v1-8k', 'moonshot-v1-32k', 'moonshot-v1-128k', 'kimi-latest'],
  },
  zhipu: {
    base_url: 'https://open.bigmodel.cn/api/paas/v4',
    models: ['glm-4-plus', 'glm-4-flash', 'glm-4-air', 'glm-4-long'],
  },
  groq: {
    base_url: 'https://api.groq.com/openai/v1',
    models: ['llama-4-scout-17b-16e-instruct', 'deepseek-r1-distill-llama-70b', 'qwen-2.5-32b'],
  },
  together: {
    base_url: 'https://api.together.xyz/v1',
    models: ['meta-llama/Llama-4-Maverick-17B-128E-Instruct', 'deepseek-ai/DeepSeek-V3', 'Qwen/Qwen3-235B-A22B'],
  },
  dashscope: {
    base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    models: ['qwen-plus', 'qwen-turbo', 'qwen-max', 'qwen3.7-flash-2026-07-15'],
  },
  openrouter: {
    base_url: 'https://openrouter.ai/api/v1',
    models: ['openai/gpt-4o-mini', 'openai/gpt-4.1-mini', 'deepseek/deepseek-chat', 'qwen/qwen3-235b-a22b'],
  },
  custom: { base_url: '', models: [] },
}

const INFO_PRESETS: (Informant & { desc: string })[] = [
  { name: '老鬼', personality: '混迹江湖多年的情报贩子，曾是小偷和骗子，说话痞气带黑话，消息不一定可靠', reliability: 0.7, desc: '情报贩子' },
  { name: '眼镜', personality: '退休法医，严谨较真，说话专业但不卖关子，提供的分析比较靠谱', reliability: 0.9, desc: '退休法医' },
  { name: '小六', personality: '街头混混，胆小怕事，说话吞吞吐吐，消息经常是道听途说', reliability: 0.4, desc: '街头混混' },
  { name: '红姐', personality: '酒吧老板娘，人脉广消息灵通，说话泼辣直接，但偶尔夸大其词', reliability: 0.75, desc: '酒吧老板' },
  { name: '老陈', personality: '退休刑警，经验丰富，说话沉稳老练，不轻易下结论但分析到位', reliability: 0.85, desc: '退休刑警' },
]

export default function SettingsPage() {
  const nav = useNavigate()
  const [llm, setLlm] = useState<LLM>({ api_key: '', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat', temperature: 0.85, max_tokens: 4096, compatibility_mode: 'auto', extra_body: {} })
  const [informant, setInformant] = useState<Informant>({ name: '老鬼', personality: '混迹江湖多年的情报贩子，说话痞气，消息不一定可靠', reliability: 0.7 })
  const [saved, setSaved] = useState(false)
  const [loading, setLoading] = useState(true)
  const [provider, setProvider] = useState('deepseek')
  const [customModel, setCustomModel] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<{ ok: boolean; reply?: string; error?: string } | null>(null)
  const [extraBodyText, setExtraBodyText] = useState('{}')
  const [formError, setFormError] = useState<string | null>(null)
  const [bgm, setBgm] = useState<BgmPreference>(() => getBgmPreference())
  const [volumes, updateVolumes] = useState(getVolumes)
  const [environment, updateEnvironment] = useState(getEnvEnabled)
  const [imageLlm, setImageLlm] = useState<ImageLLM>({ enabled: false, api_key: '', base_url: '', model: '', size: '1024x1024' })
  const [pexels, setPexels] = useState<Pexels>({ enabled: false, api_key: '' })
  const [pexelsTesting, setPexelsTesting] = useState(false)
  const [pexelsTestResult, setPexelsTestResult] = useState<{ ok: boolean; error?: string | null } | null>(null)
  const [imgTesting, setImgTesting] = useState(false)
  const [imgTestResult, setImgTestResult] = useState<{ ok: boolean; error?: string | null } | null>(null)
  const [customTracks, setCustomTracks] = useState<CustomTrack[]>([])

  useEffect(() => {
    fetchCustomTracks().then(setCustomTracks)
    api.getSettings().then(s => {
      setLlm(s.llm)
      setExtraBodyText(JSON.stringify(s.llm.extra_body ?? {}, null, 2))
      setInformant(s.informant)
      if (s.image_llm) setImageLlm(s.image_llm)
      if (s.pexels) setPexels(s.pexels)
      const found = Object.entries(PROVIDERS).find(([, v]) => v.base_url === s.llm.base_url)
      if (found) { setProvider(found[0]); setCustomModel(!found[1].models.includes(s.llm.model)) }
      else { setProvider('custom'); setCustomModel(true) }
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [])

  const handleProvider = (key: string) => {
    setProvider(key)
    const p = PROVIDERS[key]
    if (key !== 'custom') { setLlm({ ...llm, base_url: p.base_url, model: p.models[0] }); setCustomModel(false) }
    else setCustomModel(true)
  }

  const handlePreset = (p: typeof INFO_PRESETS[number]) => {
    setInformant({ name: p.name, personality: p.personality, reliability: p.reliability })
  }

  const handleSave = async () => {
    try {
      const extra_body = JSON.parse(extraBodyText || '{}')
      if (!extra_body || Array.isArray(extra_body) || typeof extra_body !== 'object') throw new Error('extra_body 必须是 JSON 对象')
      await api.updateSettings({ llm: { ...llm, extra_body }, informant, image_llm: imageLlm, pexels })
      setFormError(null)
      setSaved(true); setTimeout(() => setSaved(false), 2000)
    } catch (e: unknown) {
      setFormError(e instanceof SyntaxError ? '高级参数不是有效 JSON' : (e as Error).message)
    }
  }

  const handleTest = async () => {
    setTesting(true); setTestResult(null)
    try {
      const extra_body = JSON.parse(extraBodyText || '{}')
      if (!extra_body || Array.isArray(extra_body) || typeof extra_body !== 'object') throw new Error('extra_body 必须是 JSON 对象')
      const res = await api.testConnection({ llm: { ...llm, extra_body }, informant })
      setTestResult(res)
    } catch (e: unknown) {
      setTestResult({ ok: false, error: (e as Error).message })
    }
    setTesting(false)
  }

  if (loading) return <div className="set-page"><div className="set-inner"><div className="set-loading">正在调取配置档案...</div></div></div>

  const curModels = PROVIDERS[provider]?.models || []

  return (
    <div className="set-page">
      <div className="set-inner">
        <header className="set-header">
          <button className="wb-button" type="button" onClick={() => nav('/')}>
            <Icons.arrowLeft size={14} />返回
          </button>
          <div className="set-title-group">
            <span className="wb-eyebrow">DESK CONFIGURATION</span>
            <h1 className="set-title"><Icons.settings size={20} />设置</h1>
          </div>
          <span style={{ width: 92 }} aria-hidden="true" />
        </header>

        {/* LLM 设置 */}
        <section className="set-section" aria-labelledby="set-llm-title">
          <h2 className="set-section-title" id="set-llm-title"><Icons.brain size={16} />大模型配置</h2>
          <p className="set-section-desc">选择 API 服务商和模型，或自定义接入</p>

          <div className="set-row">
            <div className="set-col">
              <label className="set-label" htmlFor="set-provider">服务商</label>
              <select id="set-provider" className="set-select" value={provider} onChange={e => handleProvider(e.target.value)}>
                <option value="deepseek">DeepSeek (深度求索)</option>
                <option value="openai">OpenAI</option>
                <option value="siliconflow">硅基流动</option>
                <option value="moonshot">Moonshot</option>
                <option value="zhipu">智谱 AI</option>
                <option value="groq">Groq</option>
                <option value="together">Together AI</option>
                <option value="dashscope">阿里云百炼 / DashScope</option>
                <option value="openrouter">OpenRouter</option>
                <option value="custom">自定义...</option>
              </select>
            </div>
            <div className="set-col">
              {!customModel && curModels.length > 0 ? (
                <>
                  <label className="set-label" htmlFor="set-model">模型</label>
                  <select id="set-model" className="set-select" value={llm.model} onChange={e => setLlm({ ...llm, model: e.target.value })}>
                    {curModels.map(m => <option key={m} value={m}>{m}</option>)}
                  </select>
                </>
              ) : (
                <>
                  <label className="set-label" htmlFor="set-model">模型名称</label>
                  <input id="set-model" className="set-input" value={llm.model} onChange={e => setLlm({ ...llm, model: e.target.value })} placeholder="输入模型名称..." />
                </>
              )}
            </div>
          </div>

          <label className="set-check">
            <input type="checkbox" checked={customModel} onChange={e => setCustomModel(e.target.checked)} />
            使用自定义模型 ID
          </label>

          <div className="set-row" style={{ alignItems: 'flex-end' }}>
            <div className="set-col" style={{ flex: 1 }}>
              <label className="set-label" htmlFor="set-apikey">API Key</label>
              <input id="set-apikey" className="set-input" type="password" value={llm.api_key} onChange={e => setLlm({ ...llm, api_key: e.target.value })} placeholder="sk-xxxxxxxx" />
            </div>
            <button className="set-test-btn" type="button" onClick={handleTest} disabled={testing}>
              {testing ? '测试中...' : <span className="dt-icon-label"><Icons.link size={13} />测试</span>}
            </button>
          </div>

          {provider === 'custom' && (
            <>
              <label className="set-label" htmlFor="set-baseurl">Base URL</label>
              <input id="set-baseurl" className="set-input" value={llm.base_url} onChange={e => setLlm({ ...llm, base_url: e.target.value })} placeholder="https://api.example.com/v1" />
            </>
          )}

          <div className="set-row">
            <div className="set-col">
              <label className="set-label" htmlFor="set-compat">协议兼容模式</label>
              <select id="set-compat" className="set-select" value={llm.compatibility_mode} onChange={e => setLlm({ ...llm, compatibility_mode: e.target.value as CompatibilityMode })}>
                <option value="auto">自动识别（推荐）</option>
                <option value="modern">新版参数（max_completion_tokens）</option>
                <option value="legacy">传统中转站（max_tokens）</option>
              </select>
            </div>
            <div className="set-col">
              <div className="set-label">兼容提示</div>
              <div className="set-helper">官方 OpenAI 通常选自动；中转站返回参数错误时切换传统模式。</div>
            </div>
          </div>

          <label className="set-label" htmlFor="set-extrabody">高级请求参数（JSON，可选）</label>
          <textarea
            id="set-extrabody"
            className="set-input set-mono"
            style={{ height: 64, resize: 'vertical' }}
            value={extraBodyText}
            onChange={e => setExtraBodyText(e.target.value)}
            placeholder={'例如：{"enable_thinking": false}'}
            spellCheck={false}
          />

          {testResult && (
            <div className={`set-status ${testResult.ok ? 'is-ok' : 'is-error'}`} role="status">
              {testResult.ok
                ? <span className="dt-icon-label"><Icons.check size={14} /><b>{llm.model}</b> 响应正常 — “{testResult.reply}”</span>
                : <span className="dt-icon-label"><Icons.warning size={14} />{testResult.error}</span>}
            </div>
          )}

          {formError && <div className="set-status is-error" role="alert">{formError}</div>}

          <div className="set-row">
            <div className="set-col">
              <label className="set-label" htmlFor="set-temperature">Temperature: {llm.temperature ?? '模型默认'}</label>
              <input id="set-temperature" className="set-input" type="range" min="0" max="2" step="0.05" value={llm.temperature ?? 1} disabled={llm.temperature === null}
                onChange={e => setLlm({ ...llm, temperature: parseFloat(e.target.value) })} />
              <div className="set-range-hint"><span>精确</span><span>创意</span></div>
            </div>
            <div className="set-col">
              <label className="set-label" htmlFor="set-maxtokens">Max Tokens</label>
              <select id="set-maxtokens" className="set-select" value={llm.max_tokens} onChange={e => setLlm({ ...llm, max_tokens: parseInt(e.target.value) })}>
                {[2048, 4096, 8192, 16384, 32768].map(n => <option key={n} value={n}>{n}</option>)}
              </select>
            </div>
          </div>
        </section>

        {/* 生图模型 */}
        <section className="set-section" aria-labelledby="set-image-title">
          <h2 className="set-section-title" id="set-image-title"><Icons.image size={16} />案件图片</h2>
          <p className="set-section-desc">优先从 Pexels 检索并保存本地素材；找不到合适图片时，才使用下面的生图模型兜底</p>

          <div className="set-check" style={{ marginTop: 0 }}>
            <input
              id="set-pexels-enabled"
              type="checkbox"
              checked={pexels.enabled}
              onChange={e => setPexels({ ...pexels, enabled: e.target.checked })}
            />
            <label htmlFor="set-pexels-enabled">启用 Pexels 图片检索</label>
          </div>
          {pexels.enabled && (
            <>
              <div className="set-row" style={{ marginTop: 12 }}>
                <div className="set-col">
                  <label className="set-label" htmlFor="set-pexels-key">Pexels API Key</label>
                  <input
                    id="set-pexels-key"
                    className="set-input"
                    type="password"
                    value={pexels.api_key}
                    onChange={e => setPexels({ ...pexels, api_key: e.target.value })}
                    placeholder={pexels.api_key ? '' : '已保存（留空则沿用原 Key，输入以覆盖）'}
                  />
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 12 }}>
                <button
                  type="button"
                  className="set-test-btn"
                  disabled={pexelsTesting}
                  onClick={async () => {
                    setPexelsTesting(true)
                    setPexelsTestResult(null)
                    try {
                      const api_key = pexels.api_key || '__MASKED__:'
                      const result = await api.testPexelsConnection({ pexels: { ...pexels, api_key } })
                      setPexelsTestResult(result)
                    } catch (e) {
                      setPexelsTestResult({ ok: false, error: (e as Error).message })
                    }
                    setPexelsTesting(false)
                  }}
                >
                  {pexelsTesting ? '检索测试中...' : '测试图片检索'}
                </button>
                {pexelsTestResult && (
                  <span className={`set-status ${pexelsTestResult.ok ? 'is-ok' : 'is-error'}`} style={{ marginTop: 0, flex: 1 }}>
                    {pexelsTestResult.ok ? 'Pexels 图片检索正常，可以使用' : pexelsTestResult.error || '测试失败'}
                  </span>
                )}
              </div>
            </>
          )}

          <div className="set-check" style={{ marginTop: 0 }}>
            <input
              type="checkbox"
              checked={imageLlm.enabled}
              onChange={e => {
                // 开关即时生效：勾选/取消立即持久化，避免退出设置页后丢失
                const next = { ...imageLlm, enabled: e.target.checked }
                setImageLlm(next)
                void api.updateSettings({
                  llm: { ...llm, extra_body: (() => { try { return JSON.parse(extraBodyText || '{}') } catch { return {} } })() },
                  informant,
                  image_llm: next,
                  pexels,
                }).catch(() => undefined)
              }}
            />
            启用生图功能
          </div>

          {imageLlm.enabled && (
            <>
              <div className="set-row">
                <div className="set-col">
                  <label className="set-label" htmlFor="set-img-baseurl">Base URL</label>
                  <input id="set-img-baseurl" className="set-input" value={imageLlm.base_url} onChange={e => setImageLlm({ ...imageLlm, base_url: e.target.value })} placeholder="https://api.openai.com/v1" />
                </div>
                <div className="set-col">
                  <label className="set-label" htmlFor="set-img-model">模型</label>
                  <input id="set-img-model" className="set-input" value={imageLlm.model} onChange={e => setImageLlm({ ...imageLlm, model: e.target.value })} placeholder="dall-e-3 / flux-schnell / ..." />
                </div>
              </div>
              <div className="set-row">
                <div className="set-col">
                  <label className="set-label" htmlFor="set-img-key">API Key</label>
                  <input id="set-img-key" className="set-input" type="password" value={imageLlm.api_key} onChange={e => setImageLlm({ ...imageLlm, api_key: e.target.value })} placeholder="sk-xxxxxxxx" />
                </div>
                <div className="set-col">
                  <label className="set-label" htmlFor="set-img-size">尺寸</label>
                  <select id="set-img-size" className="set-select" value={imageLlm.size} onChange={e => setImageLlm({ ...imageLlm, size: e.target.value })}>
                    <option value="256x256">256×256（仅测试）</option>
                    <option value="512x512">512×512（快）</option>
                    <option value="1024x1024">1024×1024（推荐）</option>
                    <option value="1024x1792">1024×1792（竖版）</option>
                  </select>
                </div>
              </div>

              <div className="set-label">API Key</div>
              <input
                className="set-input"
                type="password"
                value={imageLlm.api_key}
                onChange={e => setImageLlm({ ...imageLlm, api_key: e.target.value })}
                placeholder={imageLlm.api_key ? '' : '已保存（留空则沿用原 Key，输入以覆盖）'}
                style={imageLlm.api_key ? undefined : { color: 'transparent', textShadow: '0 0 6px rgba(36,42,43,0.55)' }}
              />

              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 12 }}>
                <button
                  type="button"
                  className="set-test-btn"
                  disabled={imgTesting}
                  onClick={async () => {
                    setImgTesting(true)
                    setImgTestResult(null)
                    try {
                      const extra = imageLlm.api_key ? {} : { api_key: '__MASKED__:' }
                      const res = await api.testImageConnection({ llm: { ...llm, extra_body: {} }, informant, image_llm: { ...imageLlm, ...extra }, size: '256x256' })
                      setImgTestResult(res)
                    } catch (e) {
                      setImgTestResult({ ok: false, error: (e as Error).message })
                    }
                    setImgTesting(false)
                  }}
                >
                  {imgTesting ? '生成测试图中...' : '测试生图配置'}
                </button>
                {imgTestResult && (
                  <span className={`set-status ${imgTestResult.ok ? 'is-ok' : 'is-error'}`} style={{ marginTop: 0, flex: 1 }}>
                    {imgTestResult.ok ? '生图配置正常，可以使用' : imgTestResult.error || '测试失败'}
                  </span>
                )}
              </div>

              <div className="set-footnote" style={{ textAlign: 'left' }}>
                生成案件时会自动绘制插图（人物肖像、现场与站点剧情配图），在案件发布后后台生成，不阻塞游玩。
                保存设置时留空 API Key 即沿用已保存的 Key。
              </div>
            </>
          )}
        </section>

        {/* 背景音乐 */}
        <section className="set-section" aria-labelledby="set-bgm-title">
          <h2 className="set-section-title" id="set-bgm-title"><Icons.volume size={16} />背景音乐</h2>
          <p className="set-section-desc">选择调查时的背景氛围，可随时切换或关闭；取证与界面音效不受影响</p>
          <div className="set-row">
            <div className="set-col">
              <label className="set-label" htmlFor="audio-master">总音量 · {Math.round(volumes.master * 100)}%</label>
              <input id="audio-master" type="range" min="0" max="1" step="0.01" value={volumes.master} onChange={event => {
                const next = { ...volumes, master: Number(event.target.value) }
                updateVolumes(next); setVolume(next.master, next.effects)
              }} />
            </div>
            <div className="set-col">
              <label className="set-label" htmlFor="audio-effects">操作音效 · {Math.round(volumes.effects * 100)}%</label>
              <input id="audio-effects" type="range" min="0" max="1" step="0.01" value={volumes.effects} onChange={event => {
                const next = { ...volumes, effects: Number(event.target.value) }
                updateVolumes(next); setVolume(next.master, next.effects)
              }} />
            </div>
          </div>
          <label className="set-label" style={{ display: 'flex', gap: 10, marginBottom: 16 }}>
            <input type="checkbox" checked={environment} onChange={event => { updateEnvironment(event.target.checked); setEnvEnabled(event.target.checked) }} />
            播放案件环境声（独立于配乐，仅在设定中有相应天气时播放）
          </label>
          <div className="set-bgm-list" role="radiogroup" aria-label="背景音乐">
            {BGM_OPTIONS.map(opt => (
              <button
                key={opt.key}
                type="button"
                role="radio"
                aria-checked={bgm === opt.key}
                className={`set-bgm-item${bgm === opt.key ? ' is-active' : ''}`}
                onClick={() => { setBgm(opt.key); setBgmPreference(opt.key) }}
              >
                <span className="set-bgm-mark"><i /></span>
                <span>
                  <span className="set-preset-name">{opt.label}</span>
                  <span className="set-preset-desc">{opt.desc}</span>
                </span>
              </button>
            ))}
            {customTracks.length > 0 && (
              <>
                <div className="set-label" style={{ marginTop: 16 }}>电影配乐（自定义 · public/audio/custom/）</div>
                {customTracks.map(t => {
                  const pref = `custom:${t.file}` as BgmPreference
                  return (
                    <button
                      key={t.file}
                      type="button"
                      role="radio"
                      aria-checked={bgm === pref}
                      className={`set-bgm-item${bgm === pref ? ' is-active' : ''}`}
                      onClick={() => { setBgm(pref); setBgmPreference(pref) }}
                    >
                      <span className="set-bgm-mark"><i /></span>
                      <span>
                        <span className="set-preset-name" style={{ textTransform: 'capitalize' }}>{t.label}</span>
                        <span className="set-preset-desc">本地自定义曲目</span>
                      </span>
                    </button>
                  )
                })}
              </>
            )}
          </div>
          <div className="set-footnote" style={{ textAlign: 'left', marginTop: 10 }}>
            部分曲目来自 Kevin MacLeod（incompetech.com，CC BY 4.0）与 OpenGameArt.org 社区（CC0 / CC BY 3.0）。
            想用自己的电影配乐？把 mp3/m4a 文件放进 client/public/audio/custom/ 目录即可。
          </div>
        </section>

        {/* 线人设置 */}
        <section className="set-section" aria-labelledby="set-informant-title">
          <h2 className="set-section-title" id="set-informant-title"><Icons.user size={16} />线人角色配置</h2>
          <p className="set-section-desc">选择预设或自定义调查中的情报线人</p>

          <div className="set-label">预设角色</div>
          <div className="set-preset-row">
            {INFO_PRESETS.map(p => (
              <button key={p.name} type="button" onClick={() => handlePreset(p)}
                className={`set-preset${informant.name === p.name ? ' is-active' : ''}`}>
                <span className="set-preset-name">{p.name}</span>
                <span className="set-preset-desc">{p.desc} · {Math.round(p.reliability * 100)}%可靠</span>
              </button>
            ))}
          </div>

          <div className="set-row">
            <div className="set-col">
              <label className="set-label" htmlFor="set-informant-name">角色名</label>
              <input id="set-informant-name" className="set-input" value={informant.name} onChange={e => setInformant({ ...informant, name: e.target.value })} />
            </div>
            <div className="set-col">
              <label className="set-label" htmlFor="set-reliability">可靠度: {Math.round(informant.reliability * 100)}%</label>
              <input id="set-reliability" className="set-input" type="range" min="0" max="1" step="0.05" value={informant.reliability}
                onChange={e => setInformant({ ...informant, reliability: parseFloat(e.target.value) })} />
            </div>
          </div>

          <label className="set-label" htmlFor="set-personality">性格描述</label>
          <textarea id="set-personality" className="set-input" style={{ height: 60, resize: 'vertical' }} value={informant.personality}
            onChange={e => setInformant({ ...informant, personality: e.target.value })} />
        </section>

        <button className="set-save-btn" type="button" onClick={handleSave}>
          {saved ? <span className="dt-icon-label"><Icons.check size={16} />已保存</span> : <span className="dt-icon-label"><Icons.settings size={16} />保存设置</span>}
        </button>
        <div className="set-footnote">保存后立即生效，无需重启</div>
      </div>
    </div>
  )
}
