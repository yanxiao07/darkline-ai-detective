import { SiWechat } from 'react-icons/si'
import { Icons } from '../ui/icons'
import type { Character, SiteContentBlock } from '../../types'

interface Props {
  people: Character[]
  blocks: SiteContentBlock[]
  activePerson: string | null
  activeChat: string | null
  search: string
  onSearch: (query: string) => void
  onPerson: (name: string) => void
  onChat: (id: string) => void
}

export function WeChatSidebar({ people, blocks, activePerson, activeChat, search, onSearch, onPerson, onChat }: Props) {
  const query = search.trim().toLocaleLowerCase()
  return <aside className="wechat-sidebar" aria-label="微信会话列表">
    <div className="wc-sidebar-heading"><SiWechat size={21} /><strong>微信</strong></div>
    <label className="wc-search"><Icons.search size={15} />
      <input aria-label="搜索微信会话" placeholder="搜索人物、聊天记录" value={search} onChange={event => onSearch(event.target.value)} />
    </label>
    <div className="wc-contact-list">
      {people.length > 0 && <h3 className="wc-list-label">联系人</h3>}
      {people.filter(person => `${person.name} ${person.occupation}`.toLocaleLowerCase().includes(query)).map(person => (
        <button type="button" key={person.id} className={`wc-contact${activePerson === person.id ? ' is-active' : ''}`}
          aria-label={`与${person.name}对话`} aria-pressed={activePerson === person.id} onClick={() => onPerson(person.id)}>
          <span className="wc-avatar">{person.portrait_url ? <img src={person.portrait_url} alt="" /> : person.name[0]}</span>
          <span className="wc-contact-copy"><strong>{person.name}</strong><small>{person.occupation}</small></span>
        </button>
      ))}
      <h3 className="wc-list-label">聊天备份 <span>{blocks.length}</span></h3>
      {blocks.filter(block => `${block.title} ${block.raw_content} ${block.metadata?.participants || ''}`.toLocaleLowerCase().includes(query)).map(block => {
        const name = block.metadata?.participants || block.title.replace(/^微信聊天记录[:：]\s*/, '')
        const preview = block.raw_content.split('\n').find(line => line.trim() && !line.startsWith('[')) || ''
        return <button type="button" key={block.id} className={`wc-contact wc-archive-contact${activeChat === block.id ? ' is-active' : ''}`}
          onClick={() => onChat(block.id)} aria-pressed={activeChat === block.id}>
          <span className="wc-avatar wc-avatar-archive">{name[0]}</span>
          <span className="wc-contact-copy"><strong>{name}</strong><small>{preview.replace(/^[^：:]{1,12}[:：]\s*/, '')}</small></span>
          {block.linked_clue_ids.length > 0 && <span className="wc-contact-mark">取证</span>}
        </button>
      })}
      {query && !people.some(person => `${person.name} ${person.occupation}`.toLocaleLowerCase().includes(query))
        && !blocks.some(block => `${block.title} ${block.raw_content} ${block.metadata?.participants || ''}`.toLocaleLowerCase().includes(query))
        && <p className="wc-empty-note">没有匹配的会话，试试其他姓名或关键词。</p>}
    </div>
    <p className="wc-sidebar-note"><Icons.lock size={12} />聊天记录保存在本次调查</p>
  </aside>
}
