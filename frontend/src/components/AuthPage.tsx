import { FormEvent, useState } from 'react'
import { ArrowRight, LoaderCircle, LogIn, UserPlus } from 'lucide-react'
import { api, type AuthResponse } from '../lib/api'
import schoolLogo from '../assets/hunan-polytechnic-logo.png'

type Props = { onAuthenticated: (auth: AuthResponse) => void }
type Mode = 'login' | 'register'

export default function AuthPage({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<Mode>('login')
  const [usernameOrEmail, setUsernameOrEmail] = useState('')
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  function switchMode(next: Mode) {
    setMode(next)
    setError('')
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setError('')

    if (mode === 'login' && (!usernameOrEmail.trim() || !password)) {
      setError('请输入用户名或邮箱，以及密码。')
      return
    }
    if (mode === 'register' && (!username.trim() || password.length < 8)) {
      setError('用户名不能为空，密码至少需要 8 位。')
      return
    }

    setBusy(true)
    try {
      const auth = mode === 'login'
        ? await api.login(usernameOrEmail.trim(), password)
        : await api.register({
          username: username.trim(),
          email: email.trim() || undefined,
          password,
          display_name: displayName.trim() || undefined,
        })
      onAuthenticated(auth)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '操作失败，请稍后重试。')
    } finally {
      setBusy(false)
    }
  }

  return <main className="auth-page">
    <section className="auth-card" aria-labelledby="auth-title">
      <div className="auth-school-brand">
        <img src={schoolLogo} alt="湖南水利水电职业技术学院" />
      </div>
      <div className="auth-brand-mark" aria-hidden="true"><img src="/favicon.svg" alt="" /></div>
      <p className="auth-eyebrow">YUNSTACK LEARNING SPACE</p>
      <h1 id="auth-title">欢迎来到云栈</h1>
      <p className="auth-description">登录后，你的对话、课程练习和学习进度会安全保存。</p>

      <div className="auth-tabs" role="tablist" aria-label="登录或注册">
        <button type="button" role="tab" aria-selected={mode === 'login'} className={mode === 'login' ? 'active' : ''} onClick={() => switchMode('login')}><LogIn size={15} />登录</button>
        <button type="button" role="tab" aria-selected={mode === 'register'} className={mode === 'register' ? 'active' : ''} onClick={() => switchMode('register')}><UserPlus size={15} />注册</button>
      </div>

      <form className="auth-form" onSubmit={submit}>
        {mode === 'login' ? <label>用户名或邮箱
          <input value={usernameOrEmail} onChange={event => setUsernameOrEmail(event.target.value)} autoComplete="username" placeholder="输入用户名或邮箱" autoFocus />
        </label> : <>
          <label>用户名
            <input value={username} onChange={event => setUsername(event.target.value)} autoComplete="username" placeholder="至少 2 个字符" autoFocus />
          </label>
          <label>显示名称 <span className="auth-optional">可选</span>
            <input value={displayName} onChange={event => setDisplayName(event.target.value)} autoComplete="nickname" placeholder="例如：小明" />
          </label>
          <label>邮箱 <span className="auth-optional">可选</span>
            <input type="email" value={email} onChange={event => setEmail(event.target.value)} autoComplete="email" placeholder="name@example.com" />
          </label>
        </>}
        <label>密码
          <input type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} placeholder={mode === 'login' ? '输入密码' : '至少 8 位'} />
        </label>
        {error && <div className="auth-error" role="alert">{error}</div>}
        <button className="auth-submit" type="submit" disabled={busy}>
          {busy ? <LoaderCircle className="spin" size={16} /> : mode === 'login' ? <LogIn size={16} /> : <UserPlus size={16} />}
          {busy ? '正在处理…' : mode === 'login' ? '登录云栈' : '创建账户'}
          {!busy && <ArrowRight size={15} />}
        </button>
      </form>
      <p className="auth-footnote">不同账户之间的对话和练习相互隔离。</p>
    </section>
  </main>
}
