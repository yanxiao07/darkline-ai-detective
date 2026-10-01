import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Icons } from '../components/ui/icons'
import { getEnvEnabled, getMuted, getVolumes, playSnowboundAmbient, setAtmosphereTension, setEnvEnabled, setVolume, stopAllAudio, toggleMute } from '../services/audioManager'
import '../styles/atmosphere.css'

const SCENES = [
  { name: '雪夜', file: 'exterior', alt: '雪夜中孤立的山间旅馆', caption: '路在傍晚封了。八位住客，谁都没能下山。' },
  { name: '走廊', file: 'corridor', alt: '雪光照进空走廊', caption: '走廊很安静。你却在两份记录里，找到了不同的时间。' },
  { name: '接待处', file: 'reception', alt: '旅馆接待处的旧台账', caption: '有些话，要把证据摆在面前，才会被重新说起。' },
]
const RECORDS = [
  { id: 'statement', name: '前台证词', source: '旅馆工作群 · 前台周宁', time: '次日 08:12', scene: 0, text: '昨晚我一直在一楼。后来突然停电，监控也黑了，应该就是停电弄的。我忙着找应急灯，没注意楼上。\n\n至于林先生，他晚饭后就上楼了。我不知道他什么时候出去的。', note: '证词中的解释还没有得到记录佐证。' },
  { id: 'camera', name: '监控归档', source: '录像机 · 二楼东侧走廊', time: '21:42:08', scene: 1, text: '21:41:56　录像正常，走廊灯亮。\n21:42:08　画面变黑，录像停止。\n21:42:09　记录结束。\n\n录像机与供电台账均使用旅馆统一校准的时钟。归档只记录画面中断，没有记录中断原因。', note: '黑屏说明录像中断，原因仍待调查。' },
  { id: 'power', name: '供电日志', source: '值班电工 · 全楼供电台账', time: '22:16:32', scene: 2, text: '21:30—22:16　旅馆各楼层与录像机供电正常。\n22:16:32　全楼停电。\n22:21:10　应急电源投入。\n\n本日志与录像机使用同一校准时钟。今夜仅此一次停电，无局部断电记录。', note: '这份记录覆盖录像中断前后的供电情况。' },
  { id: 'road', name: '道路通告', source: '山路管理站 · 封路公告', time: '18:05', scene: 0, text: '受持续暴雪影响，下山道路已封闭。预计次日上午十点后重新评估通行条件。\n\n旅馆住客请留在室内，勿尝试步行下山。', note: '这说明住客为何滞留，但没有解释监控中断。' },
]
const FOLLOWUP = { id: 'followup', name: '前台补充证词', source: '旅馆工作群 · 前台周宁', time: '举证后', scene: 2, text: '……你说得对，时间对不上。我把黑屏和后来的停电混在一起了。\n\n我记起来了，十点左右送茶上去时，二楼灯还亮着。林先生房门外有一辆清洁推车，但我没看清是谁推过去的。\n\n我不敢说这跟他失联有关。你最好再查一下清洁值班记录。', note: '新增调查方向：清洁值班记录。推车是谁使用的，仍需另一份证据。' }

export default function AtmospherePage() {
  const [scene, setScene] = useState(0)
  const [activeId, setActiveId] = useState('statement')
  const [evidence, setEvidence] = useState<string[]>([])
  const [unlocked, setUnlocked] = useState(false)
  const [status, setStatus] = useState('先读记录，挑两份资料附在追问中。')
  const [paused, setPaused] = useState(false)
  const [sound, setSound] = useState(false)
  const [soundPending, setSoundPending] = useState(false)
  const [soundError, setSoundError] = useState<string | null>(null)
  const [environment, setEnvironment] = useState(getEnvEnabled)
  const [muted, setMuted] = useState(getMuted)
  const [volume, updateVolume] = useState(() => getVolumes().master)
  const [hint, setHint] = useState(0)
  const soundGeneration = useRef(0)
  const soundInFlight = useRef(false)
  const records = unlocked ? [...RECORDS, FOLLOWUP] : RECORDS
  const active = records.find(record => record.id === activeId) || RECORDS[0]

  useEffect(() => {
    const session = soundGeneration
    stopAllAudio()
    return () => { session.current++; stopAllAudio() }
  }, [])

  const selectRecord = (id: string) => {
    const record = records.find(item => item.id === id)
    if (record) { setActiveId(id); setScene(record.scene) }
  }

  const addEvidence = () => {
    if (evidence.includes(active.id)) return
    if (evidence.length === 2) { setStatus('已附上两份资料，可以先撤下一份再替换。'); return }
    setEvidence([...evidence, active.id])
    setStatus(`已附上：${active.name}。`)
  }

  const question = () => {
    if (unlocked) { setStatus('补充证词已归档，可以继续查看。'); return }
    if (!evidence.includes('camera') || !evidence.includes('power')) {
      setStatus('这两份资料还没有指出“黑屏是停电造成的”哪里不成立。试着核对发生时间。')
      return
    }
    setUnlocked(true)
    setActiveId('followup')
    setScene(2)
    setAtmosphereTension(true)
    setStatus('补充证词已归档。你排除了一个解释，新的调查方向出现了。')
  }

  const toggleSound = async () => {
    if (soundInFlight.current) return
    if (sound) { soundGeneration.current++; stopAllAudio(); setSound(false); return }
    const generation = ++soundGeneration.current
    soundInFlight.current = true
    setSoundPending(true)
    setSoundError(null)
    try {
      await playSnowboundAmbient()
      if (generation !== soundGeneration.current) return
      setAtmosphereTension(unlocked)
      setSound(true)
      setStatus(muted ? '声音已开启，当前总静音。可点击取消静音。' : '声音已开启，随时可关闭或调低。')
    } catch (error) {
      if (generation !== soundGeneration.current) return
      stopAllAudio()
      const message = error instanceof Error ? error.message : '无法开启声音，可继续无声试玩。'
      setSoundError(message)
      setStatus(message)
    } finally {
      if (generation === soundGeneration.current) { soundInFlight.current = false; setSoundPending(false) }
    }
  }

  const reset = () => {
    setUnlocked(false); setEvidence([]); setActiveId('statement'); setScene(0); setHint(0)
    setAtmosphereTension(false)
    setStatus('调查已重新开始。先读记录，挑两份资料附在追问中。')
  }

  return (
    <main className="snowbound-page">
      <header className="snowbound-header">
        <Link to="/" className="snowbound-back"><Icons.arrowLeft size={15} />返回档案室</Link>
        <span>暗线 / 短篇试玩</span>
        <button type="button" onClick={reset}><Icons.history size={14} />重新调查</button>
      </header>

      <section className={`snowbound-cinema${paused ? ' is-paused' : ''}`} aria-label="旅馆氛围画面">
        <div className="snowbound-image-stack">
          {SCENES.map((item, index) => <img key={item.file} className={`snowbound-art${scene === index ? ' is-active' : ''}`} src={`/assets/atmosphere/snowbound-${item.file}-v1.png`} alt={scene === index ? item.alt : ''} aria-hidden={scene !== index} fetchPriority={index === 0 ? 'high' : 'auto'} />)}
          {scene === 0 && <div className="snowbound-snow" aria-hidden="true" />}
        </div>
        <div className="snowbound-intro">
          <span className="snowbound-eyebrow">山路封闭 / 失联之夜</span>
          <h1>雪线旅馆</h1>
          <p>昨夜，林先生没有回房。<br />所有人都说，停电之后什么也看不清。</p>
          <span className="snowbound-intro-note">调查目标：监控黑屏，真的由停电造成吗？</span>
        </div>
        <div className="snowbound-shot-caption" aria-live="polite">{SCENES[scene].caption}</div>
        <nav className="snowbound-shots" aria-label="氛围视角">
          {SCENES.map((item, index) => <button key={item.file} type="button" aria-pressed={scene === index} onClick={() => setScene(index)}>{item.name}</button>)}
        </nav>
        <span className="snowbound-illustration-note">氛围插画 · 推理请以记录为依据</span>
      </section>

      <div className="snowbound-controls">
        <button type="button" aria-pressed={paused} onClick={() => setPaused(!paused)}>{paused ? '继续画面' : '暂停画面'}</button>
        <button type="button" disabled={soundPending} aria-pressed={sound} onClick={toggleSound}><Icons.volume size={14} />{soundPending ? '正在开启…' : sound ? '关闭声音' : '开启声音'}</button>
        <button type="button" aria-pressed={muted} onClick={() => setMuted(toggleMute())}>{muted ? '取消静音' : '全部静音'}</button>
        <label><input type="checkbox" checked={environment} onChange={event => { setEnvironment(event.target.checked); setEnvEnabled(event.target.checked) }} />窗外风声</label>
        <label className="snowbound-volume">音量<input type="range" min="0" max="0.6" step="0.01" aria-label="试玩音量" value={Math.min(volume, 0.6)} onChange={event => { const value = Number(event.target.value); updateVolume(value); setVolume(value) }} /></label>
      </div>
      {soundError && <p className="snowbound-sound-error" role="alert">{soundError}</p>}

      <section className="snowbound-desk" aria-label="网页调查工作台">
        <nav className="snowbound-records" aria-label="调查资料">
          <div className="snowbound-section-label">01 / 查阅资料</div>
          {records.map(record => <button key={record.id} type="button" aria-current={activeId === record.id ? 'page' : undefined} onClick={() => selectRecord(record.id)}><Icons.fileText size={15} /><span>{record.name}<small>{record.time}</small></span>{record.id === 'followup' && <i>新</i>}</button>)}
          <p>没有时间限制。<br />可以随时回来核对。</p>
        </nav>

        <article className="snowbound-record" aria-label={active.name}>
          <div className="snowbound-record-address"><Icons.lock size={12} />archive.snowline / {active.id}</div>
          <div className="snowbound-record-heading"><span>{active.source}</span><h2>{active.name}</h2><time>{active.time}</time></div>
          <p className="snowbound-record-text">{active.text}</p>
          <div className="snowbound-record-note"><Icons.lightbulb size={14} />{active.note}</div>
          <button className="snowbound-primary" type="button" disabled={evidence.includes(active.id) || active.id === 'followup'} onClick={addEvidence}><Icons.plus size={14} />{evidence.includes(active.id) ? '已加入举证' : '加入举证'}</button>
        </article>

        <aside className="snowbound-question" aria-label="举证与追问">
          <div className="snowbound-section-label">02 / 把疑点问清楚</div>
          <h2>前台 · 周宁</h2>
          <blockquote>“监控黑了，应该就是停电弄的。”</blockquote>
          <p>附上两份能检验这句话的记录，再请他重新回忆。</p>
          <div className="snowbound-attachments" aria-label="已选证据">
            {evidence.map(id => <button key={id} type="button" aria-label={`撤下：${records.find(record => record.id === id)?.name}`} onClick={() => setEvidence(evidence.filter(item => item !== id))}>{records.find(record => record.id === id)?.name}<Icons.x size={13} /></button>)}
            {!evidence.length && <span>尚未附上资料 · 0 / 2</span>}
            {evidence.length === 1 && <span>还可以附上一份资料</span>}
          </div>
          <button className="snowbound-primary" type="button" disabled={evidence.length !== 2} onClick={question}><Icons.message size={15} />追问前台</button>
          <button type="button" className="snowbound-hint-button" onClick={() => setHint(Math.min(2, hint + 1))}>给我一点方向</button>
          {hint > 0 && <p className="snowbound-hint">{hint === 1 ? '先比较黑屏发生的时间和停电发生的时间。它们的时钟一致吗？' : '把“监控归档”和“供电日志”放在一起：21:42 的黑屏，比 22:16 的停电更早。'}</p>}
        </aside>
      </section>
      <p className={`snowbound-status${unlocked ? ' is-unlocked' : ''}`} role="status">{unlocked && <Icons.check size={16} />}{status}</p>
      <footer className="snowbound-footer">记录会留下矛盾。你的工作，是找到它。<span>短篇试玩 · 本段到新增调查方向为止</span></footer>
    </main>
  )
}
