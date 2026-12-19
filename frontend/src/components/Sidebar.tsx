import { BookOpen, ChevronDown, GraduationCap, LoaderCircle, LogOut, MessageCircle, Plus, Trash2, X } from 'lucide-react'
import logo from '../assets/hunan-polytechnic-logo.png'
import type { SessionSummary, UserPublic } from '../lib/api'

type View = 'chat' | 'practice'
type Props = {
  view: View
  mobileOpen: boolean
  onChangeView: (view: View) => void
  onNewChat: () => void
  onClose: () => void
  sessions: SessionSummary[]
  sessionsLoading: boolean
  sessionsError: string
  loadingSessionId: string
  onSelectSession: (sessionId: string) => void
  onDeleteSession: (session: SessionSummary) => void
  user: UserPublic
  onLogout: () => void
}

export default function Sidebar({ view, mobileOpen, onChangeView, onNewChat, onClose, sessions, sessionsLoading, sessionsError, loadingSessionId, onSelectSession, onDeleteSession, user, onLogout }: Props) {
  return <>
    {mobileOpen && <button className="scrim" aria-label="关闭导航" onClick={onClose} />}
    <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
      <button className="mobile-close icon-button" onClick={onClose} aria-label="关闭"><X size={19} /></button>
      <div className="brand"><img src={logo} alt="湖南水利水电职业技术学院" /></div>
      <div className="workspace-label">学习空间 <ChevronDown size={14} /></div>
      <button className="new-chat" onClick={onNewChat}><Plus size={17} /> 开启新对话 <span>⌘ K</span></button>
      <div className="nav-caption">工作台</div>
      <nav className="side-nav" aria-label="主导航">
        <button className={view === 'chat' ? 'nav-item active' : 'nav-item'} onClick={() => { onChangeView('chat'); onClose() }}><MessageCircle size={18} /><span>学习助手</span><span className="nav-dot" /></button>
        <button className={view === 'practice' ? 'nav-item active' : 'nav-item'} onClick={() => { onChangeView('practice'); onClose() }}><BookOpen size={18} /><span>课程练习</span></button>
      </nav>
      <section className="recent-sessions" aria-label="最近对话">
        <div className="recent-heading"><span>最近对话</span>{sessionsLoading && <LoaderCircle size={13} className="sessions-spinner" aria-label="正在加载对话" />}</div>
        {sessionsError && <p className="sessions-note" role="status">对话列表暂时不可用</p>}
        {!sessionsLoading && !sessionsError && sessions.length === 0 && <p className="sessions-note">还没有历史对话</p>}
        <div className="recent-list">{sessions.map(item => <div key={item.session_id} className={`recent-session-row ${loadingSessionId === item.session_id ? 'loading' : ''}`}>
          <button className="recent-session" title={`${item.title}\n${item.preview}`} onClick={() => onSelectSession(item.session_id)} disabled={Boolean(loadingSessionId)}>
            <span className="recent-session-title">{item.title || '新对话'}</span><span className="recent-session-preview">{loadingSessionId === item.session_id ? '正在加载…' : item.preview}</span>
          </button>
          <button className="recent-session-delete" type="button" aria-label={`删除对话：${item.title || '新对话'}`} title="删除对话" onClick={() => onDeleteSession(item)} disabled={Boolean(loadingSessionId)}><Trash2 size={14} /></button>
        </div>)}</div>
      </section>
      <div className="sidebar-bottom">
        <div className="course-mini"><div className="course-mini-icon"><GraduationCap size={17} /></div><div><strong>云计算基础</strong><small>课程学习中</small></div><span className="online-dot" /></div>
        <div className="profile"><div className="avatar">{(user.display_name || user.username || '学').slice(0, 1)}</div><div className="profile-copy"><strong>{user.display_name || user.username}</strong><small>@{user.username}</small></div><button aria-label="退出登录" title="退出登录" className="profile-logout" onClick={onLogout}><LogOut size={15} /></button></div>
      </div>
    </aside>
  </>
}
