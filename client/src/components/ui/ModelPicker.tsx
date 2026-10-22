import { useEffect, useId, useRef, useState } from 'react'
import { Icons } from './icons'
import './ModelPicker.css'

type Props = { id: string; value: string; models: string[]; onChange: (value: string) => void }

/** Editable suggestions: arbitrary model IDs remain valid without a selection. */
export default function ModelPicker({ id, value, models, onChange }: Props) {
  const [open, setOpen] = useState(false)
  const [showAll, setShowAll] = useState(true)
  const [active, setActive] = useState(-1)
  const wrapper = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const listId = useId()
  const matches = models.filter(model => showAll || model.toLowerCase().includes(value.trim().toLowerCase()))
  const options = matches.slice(0, 100)
  const expanded = open && models.length > 0
  const activeId = expanded && active >= 0 && active < options.length ? `${listId}-${active}` : undefined

  useEffect(() => {
    if (!expanded) return
    const dismiss = (event: PointerEvent) => {
      if (event.target instanceof Node && !wrapper.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', dismiss)
    return () => document.removeEventListener('pointerdown', dismiss)
  }, [expanded])

  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView({ block: 'nearest' })
  }, [activeId])

  const select = (model: string) => { onChange(model); setOpen(false); setActive(-1); input.current?.focus() }

  return <div className="model-picker" ref={wrapper} onBlur={event => {
    if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
  }}>
    <div className="model-picker-field">
      <input ref={input} id={id} className="set-input model-picker-input" value={value} role="combobox"
        aria-autocomplete="list" aria-expanded={expanded} aria-controls={expanded ? listId : undefined}
        aria-activedescendant={activeId} autoComplete="off" spellCheck={false}
        placeholder="直接填写或获取列表后搜索"
        onFocus={() => { setOpen(true); setShowAll(true); setActive(-1) }}
        onChange={event => { onChange(event.target.value); setShowAll(false); setOpen(true); setActive(-1) }}
        onKeyDown={event => {
          if (event.nativeEvent.isComposing) return
          if (event.key === 'Escape') { setOpen(false); setActive(-1) }
          else if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && models.length) {
            event.preventDefault(); setOpen(true)
            setActive(current => event.key === 'ArrowDown'
              ? Math.min(current + 1, options.length - 1)
              : Math.max(current < 0 ? options.length - 1 : current - 1, 0))
          } else if (event.key === 'Enter' && expanded && active >= 0 && options[active]) {
            event.preventDefault(); select(options[active])
          }
        }} />
      <button className="model-picker-toggle" type="button" tabIndex={-1} disabled={!models.length}
        aria-label="展开模型列表" title="展开模型列表" onMouseDown={event => event.preventDefault()}
        onClick={() => { input.current?.focus(); setShowAll(true); setActive(-1); setOpen(!expanded) }}>
        <Icons.arrowLeft size={14} style={{ transform: expanded ? 'rotate(90deg)' : 'rotate(-90deg)' }} />
      </button>
    </div>
    {expanded && <div className="model-picker-popup">
      <div className="model-picker-heading"><span>接口可用模型</span><span>{matches.length} 项</span></div>
      <div className="model-picker-options" role="listbox" id={listId} aria-label="可用模型">
        {options.map((model, index) => <button key={model} type="button" role="option" tabIndex={-1}
          id={`${listId}-${index}`} aria-selected={model === value}
          className={`model-picker-option${active === index ? ' is-active' : ''}`}
          onMouseDown={event => event.preventDefault()} onPointerMove={() => setActive(index)} onClick={() => select(model)}>
          <span>{model}</span>{model === value && <Icons.check size={14} aria-hidden="true" />}
        </button>)}
      </div>
      <p className="model-picker-footnote">{options.length
        ? `${matches.length > 100 ? '显示前 100 项，请输入筛选。' : ''}↑↓ 选择 · Enter 确认 · Esc 收起`
        : '没有匹配项，仍可直接使用填写的模型 ID。'}</p>
    </div>}
  </div>
}
