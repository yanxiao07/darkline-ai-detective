import { Icons } from '../ui/icons'
import type { CaseListItem } from '../../types'

type ArchiveTopbarProps = {
  selectedCase: CaseListItem | undefined
  caseCount: number
  onCreate: () => void
  onNavigate: (path: string) => void
  onOpenInspector: () => void
}

export function ArchiveTopbar({ selectedCase, caseCount, onCreate, onNavigate, onOpenInspector }: ArchiveTopbarProps) {
  return (
    <header className="archive-topbar">
      <div className="archive-topbar-heading">
        <span className="archive-eyebrow">当前工作区 / 档案总览</span>
        <div className="archive-title-row">
          <h1>{selectedCase?.title || '暗线档案室'}</h1>
          <span className="archive-connection"><i />推理引擎待命</span>
        </div>
      </div>

      <div className="archive-topbar-nav" aria-label="工作区工具">
        <button type="button" onClick={onCreate}>
          <Icons.plus size={16} />
          <span>新建</span>
        </button>
        <button type="button" onClick={() => onNavigate('/history')}>
          <Icons.history size={16} />
          <span>记录</span>
        </button>
        <button type="button" onClick={() => onNavigate('/settings')}>
          <Icons.settings size={16} />
          <span>设置</span>
        </button>
        <button type="button" className="archive-console-button" onClick={onOpenInspector}>
          <Icons.briefcase size={16} />
          <span>控制台</span>
        </button>
      </div>

      <div className="archive-topbar-meta">
        <span><Icons.archive size={13} /> {caseCount} 份档案</span>
        <span><i className="archive-live-dot" /> 本地资料库已同步</span>
      </div>
    </header>
  )
}
