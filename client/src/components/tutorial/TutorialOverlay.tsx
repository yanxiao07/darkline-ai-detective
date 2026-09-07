import { useState, useRef, useCallback } from 'react'
import { useTutorialStore, TUTORIAL_STEPS } from '../../stores/tutorialStore'
import { useInvestigationStore } from '../../stores/investigationStore'
import { Icons } from '../ui/icons'

export default function TutorialOverlay() {
  const { currentStep, completed, isActive, dismissed, dismissTutorial } = useTutorialStore()
  const caseTitle = useInvestigationStore(state => state.caseData?.title)
  const [collapsed, setCollapsed] = useState(false)
  const [pos, setPos] = useState({ x: 0, y: 0 })
  const [dragging, setDragging] = useState(false)
  const dragRef = useRef({ startX: 0, startY: 0, origX: 0, origY: 0 })
  const hasMoved = useRef(false)

  const onMouseDown = useCallback((e: React.MouseEvent) => {
    setDragging(true)
    hasMoved.current = false
    dragRef.current = { startX: e.clientX, startY: e.clientY, origX: pos.x, origY: pos.y }
  }, [pos])

  const onMouseMove = useCallback((e: React.MouseEvent) => {
    if (!dragging) return
    const dx = e.clientX - dragRef.current.startX
    const dy = e.clientY - dragRef.current.startY
    if (Math.abs(dx) > 2 || Math.abs(dy) > 2) hasMoved.current = true
    setPos({ x: dragRef.current.origX + dx, y: dragRef.current.origY + dy })
  }, [dragging])

  const onMouseUp = useCallback(() => setDragging(false), [])

  if (!isActive || dismissed) return null

  const step = TUTORIAL_STEPS[currentStep]
  if (!step) return null

  const progress = Math.round((completed.length / TUTORIAL_STEPS.length) * 100)
  const stepTitle = currentStep === 0 && caseTitle ? caseTitle : step.title

  return (
    <div
      className="tut-anchor"
      style={{
        right: collapsed ? 12 : undefined,
        bottom: collapsed ? 12 : undefined,
        left: collapsed ? undefined : 12,
        top: collapsed ? undefined : 12,
        transform: collapsed ? undefined : `translate(${pos.x}px, ${pos.y}px)`,
        transition: dragging ? 'none' : 'transform 0.15s ease',
      }}
      onMouseMove={onMouseMove}
      onMouseUp={onMouseUp}
      onMouseLeave={onMouseUp}
    >
      {collapsed ? (
        <button className="tut-pill" type="button" onClick={() => setCollapsed(false)}>
          <Icons.fileText size={14} />
          <span>调查须知（{currentStep + 1}/{TUTORIAL_STEPS.length}）</span>
        </button>
      ) : (
        <section className="tut-card" aria-label="调查须知">
          {/* Draggable header */}
          <div className="tut-head" onMouseDown={onMouseDown}>
            <Icons.folder size={14} />
            <span className="tut-step-badge">步骤 {currentStep + 1}/{TUTORIAL_STEPS.length}</span>
            <span style={{ flex: 1 }} />
            <button className="tut-icon-btn" type="button" onClick={() => setCollapsed(true)} aria-label="折叠" title="折叠">—</button>
            <button className="tut-icon-btn tut-icon-btn-danger" type="button" onClick={dismissTutorial} aria-label="跳过教程" title="跳过教程"><Icons.x size={12} /></button>
          </div>

          {/* Progress */}
          <div className="tut-progress" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
            <div style={{ width: `${progress}%` }} />
          </div>

          {/* Content */}
          <div className="tut-body">
            <div className="tut-title">{stepTitle}</div>
            <div className="tut-content">{step.content}</div>
          </div>

          <div className="tut-footnote">
            {step.autoComplete ? '自动检测完成...' : '完成操作后自动进入下一步'}
          </div>
          <div style={{ textAlign: 'center', marginTop: 8 }}>
            <button className="tut-skip" type="button" onClick={dismissTutorial}>跳过全部教程</button>
          </div>
        </section>
      )}
    </div>
  )
}
