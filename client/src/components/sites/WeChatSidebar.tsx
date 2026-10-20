import { SiWechat } from 'react-icons/si'
import { Icons } from '../ui/icons'
import type { Character, ConversationSummary, SiteContentBlock } from '../../types'

interface Props {
  people: Character[]
  mode: 'chats' | 'contacts'
  conversations: ConversationSummary[]
  blocks: SiteContentBlock[]
  activePerson: string | null
  activeChat: string | null
  search: string
  onSearch: (query: string) => void
  onPerson: (name: string) => void
  onChat: (id: string) => void
  syncError: boolean
  onRetry: () => void
}

export function WeChatSidebar({ people, mode, conversations, blocks, activePerson, activeChat, search, onSearch, onPerson, onChat, syncError, onRetry }: Props) {
  const query = search.trim().toLocaleLowerCase()
  const entries = mode === 'contacts' ? people : conversations.flatMap(item => {
    const person = people.find(person => person.id === item.character_id)
    return person ? [person] : []
  })
  const archives = mode === 'chats' ? blocks : []
  return <aside className="wechat-sidebar" aria-label={mode === 'contacts' ? '微信通讯录' : '微信会话列表'}>
    <div className="wc-sidebar-heading"><SiWechat size={21} /><strong>{mode === 'contacts' ? '通讯录' : '微信'}</strong></div>
    <label className="wc-search"><Icons.search size={15} />
      <input aria-label="搜索微信会话" placeholder="搜索人物、聊天记录" value={search} onChange={event => onSearch(event.target.value)} />
    </label>
    <div className="wc-contact-list">
      {entries.length > 0 && <h3 className="wc-list-label">{mode === 'contacts' ? '联系人' : '聊天'}</h3>}
      {entries.filter(person => `${person.name} ${person.occupation}`.toLocaleLowerCase().includes(query)).map(person => (
        <button type="button" key={person.id} className={`wc-contact${activePerson === person.id ? ' is-active' : ''}`}
          aria-label={person.can_chat === false ? `查看${person.name}资料` : `与${person.name}对话`} aria-pressed={activePerson === person.id} onClick={() => onPerson(person.id)}>
          <span className="wc-avatar">{person.portrait_url ? <img src={person.portrait_url} alt="" /> : person.name[0]}</span>
          <span className="wc-contact-copy"><strong>{person.name}</strong><small>{mode === 'contacts'
            ? (person.can_chat === false ? person.chat_unavailable_reason : person.occupation)
            : conversations.find(item => item.character_id === person.id)?.last_message}</small></span>
        </button>
      ))}
      {archives.length > 0 && <h3 className="wc-list-label">聊天备份 <span>{archives.length}</span></h3>}
      {archives.filter(block => `${block.title} ${block.raw_content} ${block.metadata?.participants || ''}`.toLocaleLowerCase().includes(query)).map(block => {
        const name = block.metadata?.participants || block.title.replace(/^微信聊天记录[:：]\s*/, '')
        const preview = block.raw_content.split('\n').find(line => line.trim() && !line.startsWith('[')) || ''
        return <button type="button" key={block.id} className={`wc-contact wc-archive-contact${activeChat === block.id ? ' is-active' : ''}`}
          onClick={() => onChat(block.id)} aria-pressed={activeChat === block.id}>
          <span className="wc-avatar wc-avatar-archive">{name[0]}</span>
          <span className="wc-contact-copy"><strong>{name}</strong><small>{preview.replace(/^[^：:]{1,12}[:：]\s*/, '')}</small></span>
        </button>
      })}
      {query && !entries.some(person => `${person.name} ${person.occupation}`.toLocaleLowerCase().includes(query))
        && !archives.some(block => `${block.title} ${block.raw_content} ${block.metadata?.participants || ''}`.toLocaleLowerCase().includes(query))
        && <p className="wc-empty-note">没有匹配的会话，试试其他姓名或关键词。</p>}
    </div>
    {syncError && <p className="wc-chat-notice" role="alert">会话列表未能同步。<button type="button" onClick={onRetry}>重试同步</button></p>}
    <p className="wc-sidebar-note"><Icons.lock size={12} />聊天记录保存在本次调查</p>
  </aside>
}
