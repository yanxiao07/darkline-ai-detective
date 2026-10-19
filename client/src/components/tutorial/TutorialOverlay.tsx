import { useRef } from 'react'
import { useTutorialStore, TUTORIAL_STEPS } from '../../stores/tutorialStore'
import { Icons } from '../ui/icons'
import { useInvestigationStore } from '../../stores/investigationStore'

export default function TutorialOverlay() {
  const { progress, currentStep, completed, reading, expanded, dismissed, reviewStep,
    dismissTutorial, reopen, setExpanded, review, recordReading } = useTutorialStore()
  const toggle = useRef<HTMLButtonElement>(null)
  const verdictMode = useInvestigationStore(state => state.caseData?.verdict?.mode)
  if (!progress) return null
  const index = reviewStep ?? currentStep
  const step = index === 9 && verdictMode !== 'local'
    ? { title: TUTORIAL_STEPS[9].title, content: '这份旧案卷使用叙述评估。点击“提交推理”，说明责任人物、作案机会和事后记录，并引用你实际发现的证据。评估需要模型服务；提交失败时草稿会保留。' }
    : index === 8 && progress.supportsJudgmentQuestion === false
      ? { title: TUTORIAL_STEPS[8].title, content: '这份旧案卷没有这项追问练习，可以继续调查和提交推理。' }
      : TUTORIAL_STEPS[index]
  const fold = () => { setExpanded(false); toggle.current?.focus() }
  const status = dismissed ? '已跳过' : currentStep === TUTORIAL_STEPS.length ? '教学已完成' : TUTORIAL_STEPS[currentStep].title

  return <section className="tut-guide" aria-label="调查指南" onKeyDown={event => {
    if (event.key === 'Escape' && expanded) { event.stopPropagation(); fold() }
  }}>
    <button ref={toggle} type="button" className="tut-toggle" aria-expanded={expanded} aria-controls="tutorial-content"
      onClick={() => setExpanded(!expanded)}>
      <Icons.fileText size={14} /><span>调查指南 · {status}</span><span aria-hidden="true">{expanded ? '−' : '+'}</span>
    </button>
    {expanded && <div className="tut-card" id="tutorial-content">
      <div className="tut-head">
        <span className="tut-step-badge">{reviewStep !== null ? '重看' : '当前进度'} · {Math.min(index + 1, TUTORIAL_STEPS.length)}/{TUTORIAL_STEPS.length}</span>
        <button className="tut-skip" type="button" onClick={fold}>折叠指南</button>
      </div>
      <div className="tut-progress" role="progressbar" aria-label="已掌握的教程课程" aria-valuenow={completed.length} aria-valuemin={0} aria-valuemax={TUTORIAL_STEPS.length}>
        <div style={{ width: `${completed.length / TUTORIAL_STEPS.length * 100}%` }} />
      </div>
      <div className="tut-body">
        <h2 className="tut-title">{step?.title || '教学已完成'}</h2>
        <p className="tut-content">{step?.content || '可以继续收集或回看案卷。教学进度不会限制调查和结案。'}</p>
        {dismissed && <p className="tut-footnote">已跳过本次教学，仍可重看每条指南。</p>}
      </div>
      <div className="tut-actions">
        {reviewStep !== null ? <>
          <button className="tut-skip" type="button" disabled={reviewStep === 0} onClick={() => review(reviewStep - 1)}>上一条</button>
          <button className="tut-skip" type="button" disabled={reviewStep === TUTORIAL_STEPS.length - 1} onClick={() => review(reviewStep + 1)}>下一条</button>
          <button className="tut-skip" type="button" onClick={() => review(null)}>回到当前进度</button>
        </> : <>
          {dismissed && <button className="tut-skip" type="button" onClick={reopen}>继续教学</button>}
          <button className="tut-skip" type="button" onClick={() => review(0)}>从头重看</button>
          {!dismissed && index === 8 && <button className="tut-skip" type="button" onClick={() => recordReading(progress.investigationId, 'questionSkipped')}>稍后再学</button>}
          {!dismissed && currentStep < TUTORIAL_STEPS.length && <button className="tut-skip" type="button" onClick={dismissTutorial}>跳过本次教学</button>}
          {reading.questionSkipped && !completed.includes(8) && <span className="tut-footnote">追问练习已暂缓，可在微信继续尝试。</span>}
        </>}
      </div>
    </div>}
  </section>
}
