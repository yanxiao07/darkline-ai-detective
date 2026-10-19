import { useEffect, useState } from 'react'
import { Icons } from '../ui/icons'
import { playUiSound } from '../../services/audioManager'

// ── 胜利庆祝组件 ──
export default function VictoryCelebration({ score, evaluation, onClose }: { score: number; evaluation: string; onClose: () => void }) {
  const [phase, setPhase] = useState<'reveal' | 'score' | 'done'>('reveal')
  useEffect(() => {
    playUiSound('success')
    const t1 = setTimeout(() => setPhase('score'), 600)
    const t2 = setTimeout(() => setPhase('done'), 2000)
    return () => { clearTimeout(t1); clearTimeout(t2) }
  }, [])

  const hidden = phase === 'reveal'

  return (
    <div className="inv-victory-glow">
      <div style={{
        opacity: hidden ? 0 : 1,
        transform: hidden ? 'scale(0.94) translateY(8px)' : 'none',
        transition: 'all 0.7s cubic-bezier(0.2, 0.72, 0.2, 1)',
      }}>
        <div className="inv-victory-icon"><Icons.trophy size={40} strokeWidth={1.4} /></div>
        <div className="inv-victory-title">案件破解</div>
        <div className="inv-victory-sub">真相已水落石出</div>
      </div>

      <div style={{
        opacity: phase === 'score' || phase === 'done' ? 1 : 0,
        transform: phase === 'reveal' ? 'translateY(16px)' : 'none',
        transition: 'all 0.55s ease-out 0.25s',
      }}>
        <div className="inv-victory-score-plate">
          <small>Final Score</small>
          <b>{score}</b><span>/100</span>
        </div>
      </div>

      <div style={{
        opacity: phase === 'done' ? 1 : 0,
        transition: 'opacity 0.5s ease-out 0.45s',
      }}>
        <div className="inv-victory-eval">{evaluation}</div>
        <div className="inv-result-actions">
          <button className="wb-primary" type="button" style={{ opacity: phase === 'done' ? 1 : 0.5 }} onClick={onClose}>
            查看案件档案
          </button>
        </div>
      </div>
    </div>
  )
}

