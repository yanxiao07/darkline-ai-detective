import type { Clue, Theory } from '../../types'
import { useInvestigationStore, useUIStore } from '../../stores/investigationStore'

export default function CaseReview({ theory }: { theory: Theory }) {
  const { caseData, discoveredClueIds, totalClues, timelineUnlocked } = useInvestigationStore()
  const { showClueDiscovery, setActiveTab } = useUIStore()
  if (!caseData || !timelineUnlocked) return null

  const known = new Set(discoveredClueIds)
  const recorded = new Map(caseData.clues.filter(clue => known.has(clue.id)).map(clue => [clue.id, clue]))
  const suspect = caseData.characters.find(person => person.id === theory.suspect_id)
  const openSource = (clue: Clue) => showClueDiscovery(clue, clue.analysis)
  const title = (id: string) => recorded.get(id)?.title ?? '记录缺失'

  function renderEvidence(id: string, ancestors: string[] = []) {
    const clue = recorded.get(id)
    if (!clue) return <span>记录缺失</span>

    const path = [...ancestors, id]
    const chain = caseData?.deductions?.find(item => item.result_clue_id === id)
    const testimony = caseData?.review?.testimony.find(item => item.result_clue_id === id)
    const inputs = testimony?.requires ?? chain?.requires
    return <>
      <button className="wb-button" type="button" onClick={() => openSource(clue)}>{clue.title}</button>
      {!!inputs?.length && <details>
        <summary>{testimony ? `追问来源：${testimony.speaker}` : '推理来源'}</summary>
        <ul>{inputs.filter(key => !path.includes(key)).map(key =>
          <li key={key}>{renderEvidence(key, path)}</li>)}</ul>
      </details>}
    </>
  }

  return (
    <section className="dt-case-review" aria-label="结案依据">
      <h3>结案复盘</h3>
      {suspect && <p>责任人物：{suspect.name}</p>}
      <p>证据已达到结案条件 · 已记录 {known.size}/{totalClues} 条线索</p>
      <button className="wb-button" type="button" onClick={() => setActiveTab('timeline')}>查看完整时间线</button>
      {Object.entries(theory.claim_evidence ?? {}).map(([claimId, ids]) => {
        const feedback = theory.claim_feedback?.find(item => item.id === claimId)
        return <section key={claimId}>
          <h4>{feedback?.title ?? caseData.verdict?.claims.find(item => item.id === claimId)?.title ?? claimId}</h4>
          {feedback?.matched_sets?.map(group =>
            <p key={group.join(',')}>满足主张的组合：{group.map(title).join('、')}</p>
          )}
          <small>提交的证据</small>
          <ul>{ids.map(id => <li key={id}>{renderEvidence(id)}</li>)}</ul>
        </section>
      })}
      {!!caseData.review?.refutations.length && <section aria-label="替代解释与反证">
        <h4>替代解释与反证</h4>
        {caseData.review.refutations.map(item => <div key={item.hypothesis}>
          <strong>{item.hypothesis}</strong>
          <p>{item.explanation}</p>
          <ul>{item.sources.map(({ clue_id, excerpt }) => <li key={`${clue_id}:${excerpt}`}>
            {renderEvidence(clue_id)}
            <blockquote>{excerpt}</blockquote>
          </li>)}</ul>
        </div>)}
      </section>}
    </section>
  )
}
