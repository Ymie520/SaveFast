import { useState, type FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useToast } from '@/components/ui/Toast'
import { ApiError, forgotPassword, login, register, resetPassword, verifyEmail } from '@/lib/api'

function getToken(search: string): string {
  return new URLSearchParams(search).get('token') ?? ''
}

export function AuthView() {
  const location = useLocation()
  const navigate = useNavigate()
  const toast = useToast()
  const path = location.pathname
  const mode = path === '/register' ? 'register' : path === '/forgot-password' ? 'forgot' : path === '/reset-password' ? 'reset' : path === '/verify-email' ? 'verify' : 'login'
  const [username, setUsername] = useState('')
  const [identifier, setIdentifier] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [passwordConfirm, setPasswordConfirm] = useState('')
  const [token, setToken] = useState(getToken(location.search))
  const [loading, setLoading] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setLoading(true)
    try {
      if (mode === 'login') {
        const result = await login({ identifier, password })
        navigate('/account', { state: { welcome: `欢迎回来，${result.user.username}` } })
        return
      }
      if (mode === 'register') {
        const result = await register({ username, email, password, password_confirm: passwordConfirm })
        toast.show(result.message, 'success')
        navigate('/login')
        return
      }
      if (mode === 'forgot') {
        const result = await forgotPassword(email)
        toast.show(result.message, 'success')
        return
      }
      if (mode === 'reset') {
        const result = await resetPassword(token, password, passwordConfirm)
        toast.show(result.message, 'success')
        navigate('/login')
        return
      }
      const result = await verifyEmail(token)
      toast.show(result.message, 'success')
      navigate('/login')
    } catch (error) {
      toast.show(error instanceof ApiError ? error.message : '操作失败，请稍后重试', 'error')
    } finally {
      setLoading(false)
    }
  }

  const titles = {
    login: '登录 SaveFast',
    register: '创建 SaveFast 账号',
    forgot: '找回密码',
    reset: '设置新密码',
    verify: '验证邮箱',
  } as const
  const descriptions = {
    login: '登录后可以创建任务、保存历史，并使用会员权益。',
    register: '设置用户名和邮箱后即可登录；本地模拟邮箱会自动完成验证。',
    forgot: '输入注册邮箱，我们会发送一次性重置链接。',
    reset: '重置链接 30 分钟内有效，使用后立即失效。',
    verify: '验证成功后即可正常登录和购买会员。',
  } as const

  return <PageShell>
    <div className="mx-auto flex min-h-[calc(100vh-7rem)] max-w-page items-center justify-center px-4 py-12 sm:px-6 lg:px-8">
      <Card className="w-full max-w-md" innerClassName="p-6 sm:p-8">
        <p className="text-sm font-semibold text-brand">账号</p>
        <h1 className="mt-2 text-2xl font-bold text-primary">{titles[mode]}</h1>
        <p className="mt-2 text-sm leading-relaxed text-secondary">{descriptions[mode]}</p>
        <form className="mt-6 space-y-4" onSubmit={submit}>
          {mode === 'register' && <label className="block text-sm font-medium text-primary">用户名<input className="mt-1.5 h-11 w-full rounded-xl border border-border bg-inset px-3 text-primary outline-none focus:border-brand" type="text" autoComplete="username" placeholder="3-24 位字母、数字、下划线或短横线" value={username} onChange={(event) => setUsername(event.target.value)} minLength={3} maxLength={24} required /></label>}
          {mode === 'login' && <label className="block text-sm font-medium text-primary">用户名或邮箱<input className="mt-1.5 h-11 w-full rounded-xl border border-border bg-inset px-3 text-primary outline-none focus:border-brand" type="text" autoComplete="username" value={identifier} onChange={(event) => setIdentifier(event.target.value)} required /></label>}
          {(mode === 'register' || mode === 'forgot') && <label className="block text-sm font-medium text-primary">邮箱<input className="mt-1.5 h-11 w-full rounded-xl border border-border bg-inset px-3 text-primary outline-none focus:border-brand" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>}
          {(mode === 'login' || mode === 'register' || mode === 'reset') && <label className="block text-sm font-medium text-primary">{mode === 'reset' ? '新密码' : '密码'}<input className="mt-1.5 h-11 w-full rounded-xl border border-border bg-inset px-3 text-primary outline-none focus:border-brand" type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required /></label>}
          {(mode === 'register' || mode === 'reset') && <label className="block text-sm font-medium text-primary">确认密码<input className="mt-1.5 h-11 w-full rounded-xl border border-border bg-inset px-3 text-primary outline-none focus:border-brand" type="password" autoComplete="new-password" value={passwordConfirm} onChange={(event) => setPasswordConfirm(event.target.value)} minLength={8} required /></label>}
          {(mode === 'verify' || mode === 'reset') && <label className="block text-sm font-medium text-primary">链接令牌<input className="mt-1.5 h-11 w-full rounded-xl border border-border bg-inset px-3 text-primary outline-none focus:border-brand" value={token} onChange={(event) => setToken(event.target.value)} required /></label>}
          <Button type="submit" fullWidth loading={loading}>{mode === 'login' ? '登录' : mode === 'register' ? '注册账号' : mode === 'forgot' ? '发送重置邮件' : mode === 'reset' ? '保存新密码' : '验证邮箱'}</Button>
        </form>
        <div className="mt-5 flex flex-wrap gap-x-4 gap-y-2 text-sm text-secondary">
          {mode === 'login' && <><Link className="text-brand hover:text-brand-hover" to="/register">创建账号</Link><Link className="text-brand hover:text-brand-hover" to="/forgot-password">忘记密码</Link></>}
          {mode === 'register' && <Link className="text-brand hover:text-brand-hover" to="/login">已有账号，去登录</Link>}
          {(mode === 'forgot' || mode === 'reset' || mode === 'verify') && <Link className="text-brand hover:text-brand-hover" to="/login">返回登录</Link>}
        </div>
      </Card>
    </div>
  </PageShell>
}

export default AuthView
