import { SiWechat } from 'react-icons/si'
import { Icons } from '../ui/icons'
import type { QuestioningView, SiteContentBlock } from '../../types'

interface Props {
  questions: QuestioningView[]
  blocks: SiteContentBlock[]
  activePerson: string | null
  activeChat: string | null
  search: string
  onSearch: (query: string) => void
  onPerson: (name: string) => void
  onChat: (id: string) => void
}

export function WeChatSidebar({ questions, blocks, activePerson, activeChat, search, onSearch, onPerson, onChat }: Props) {
  const people = [...new Set(questions.map(question => question.speaker))]
  const query = search.trim().toLocaleLowerCase()
  return <aside className="wechat-sidebar" aria-label="微信会话列表">
    <div className="wc-sidebar-heading"><SiWechat size={21} /><strong>微信</strong><span>调查工作台</span></div>
    <label className="wc-search"><Icons.search size={15} />
      <input aria-label="搜索微信会话" placeholder="搜索人物、聊天记录" value={search} onChange={event => onSearch(event.target.value)} />
    </label>
    <div className="wc-contact-list">
      {people.length > 0 && <h3 className="wc-list-label">调查对话</h3>}
      {people.filter(name => name.toLocaleLowerCase().includes(query)).map(name => {
        const topics = questions.filter(question => question.speaker === name)
        const remaining = topics.filter(question => !question.completed).length
        return <button type="button" key={name} className={`wc-contact${activePerson === name ? ' is-active' : ''}`}
          aria-label={`与${name}对话`} aria-pressed={activePerson === name} onClick={() => onPerson(name)}>
          <span className="wc-avatar">{name[0]}</span>
          <span className="wc-contact-copy"><strong>{name}</strong><small>{remaining ? `${remaining} 段说法待核对` : '补充证词已记录'}</small></span>
          <span className="wc-contact-mark">{remaining ? '举证' : '已核对'}</span>
        </button>
      })}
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
      {query && !people.some(name => name.toLocaleLowerCase().includes(query))
        && !blocks.some(block => `${block.title} ${block.raw_content} ${block.metadata?.participants || ''}`.toLocaleLowerCase().includes(query))
        && <p className="wc-empty-note">没有匹配的会话，试试其他姓名或关键词。</p>}
    </div>
    <p className="wc-sidebar-note"><Icons.lock size={12} />原始备份保留，举证对话单独记录</p>
  </aside>
}
