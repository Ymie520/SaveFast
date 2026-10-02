import { useEffect, useMemo, useState } from 'react'
import { KeyRound, RefreshCw, ShieldCheck, ShieldOff, Trash2, UsersRound } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { PageShell } from '@/components/layout/PageShell'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useToast } from '@/components/ui/Toast'
import {
  ApiError,
  deleteAdminUser,
  disableAdminUser,
  enableAdminUser,
  getAdminOverview,
  resetAdminUserPassword,
} from '@/lib/api'
import type { AdminOverview, AdminUser } from '@/lib/types'

const PLAN_LABELS: Record<string, string> = { free: '免费', plus: 'Plus', pro: 'Pro' }
const ACTION_LABELS: Record<string, string> = { parse: '解析', download: '下载', summary: '总结', mindmap: '导图', qa: '问答' }

type AdminAction = 'disable' | 'enable' | 'reset' | 'delete'

function dateText(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleString('zh-CN') : '暂无'
}

function purchaseStatus(value: unknown): string {
  const status = String(value ?? '')
  if (status === 'paid') return '订阅成功'
  if (status === 'cancelled') return '已退款'
  if (status === 'failed') return '订阅失败'
  return '处理中'
}

export function AdminView() {
  const navigate = useNavigate()
  const toast = useToast()
  const [data, setData] = useState<AdminOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [actionLoading, setActionLoading] = useState<AdminAction | null>(null)
  const [deleteConfirmation, setDeleteConfirmation] = useState('')
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false)

  const loadData = async () => {
    const result = await getAdminOverview()
    setData(result)
    setSelectedId((current) => {
      if (current && result.users.some((user) => user.id === current)) return current
      return result.users.find((user) => user.role !== 'admin')?.id ?? result.users[0]?.id ?? null
    })
  }

  useEffect(() => {
    loadData()
      .catch((error) => {
        if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
          toast.show(error.status === 403 ? '当前账号没有管理员权限' : '请先登录管理员账号', 'error')
          navigate('/account')
        } else {
          toast.show(error instanceof ApiError ? error.message : '管理员数据读取失败', 'error')
        }
      })
      .finally(() => setLoading(false))
  }, [navigate, toast])

  const selectedUser = useMemo(
    () => data?.users.find((user) => user.id === selectedId) ?? null,
    [data, selectedId],
  )

  const runAction = async (action: Exclude<AdminAction, 'delete'>, user: AdminUser) => {
    setActionLoading(action)
    try {
      const result = action === 'disable'
        ? await disableAdminUser(user.id)
        : action === 'enable'
          ? await enableAdminUser(user.id)
          : await resetAdminUserPassword(user.id)
      toast.show(result.message ?? '操作已完成', 'success')
      await loadData()
    } catch (error) {
      toast.show(error instanceof ApiError ? error.message : '管理员操作失败，请稍后重试', 'error')
    } finally {
      setActionLoading(null)
    }
  }

  const deleteUser = async () => {
    if (!selectedUser || deleteConfirmation.trim().toLowerCase() !== selectedUser.email.toLowerCase()) return
    setActionLoading('delete')
    try {
      const result = await deleteAdminUser(selectedUser.id)
      toast.show(result.message ?? '用户已删除', 'success')
      setSelectedId(null)
      setDeleteConfirmation('')
      setDeleteConfirmOpen(false)
      await loadData()
    } catch (error) {
      toast.show(error instanceof ApiError ? error.message : '用户删除失败，请稍后重试', 'error')
    } finally {
      setActionLoading(null)
    }
  }

  if (loading) return <PageShell><div className="mx-auto max-w-page px-4 py-16 text-secondary">正在读取管理数据…</div></PageShell>
  if (!data) return null

  const paidUsers = data.users.filter((user) => user.entitlement.plan !== 'free').length
  const verifiedUsers = data.users.filter((user) => user.email_verified).length
  const targetIsAdmin = selectedUser?.role === 'admin'
  const canOperateSelected = Boolean(selectedUser && !targetIsAdmin)
  const stats = [
    ['账号总数', data.users.length, '已创建的账号'],
    ['有效会员', paidUsers, '当前 Plus 或 Pro'],
    ['在线账号', data.active_sessions.length, `${verifiedUsers} 个邮箱已验证`],
  ]

  return <PageShell>
    <div className="mx-auto max-w-page px-4 py-10 sm:px-6 lg:px-8">
      <header className="savefast-motion-rise flex flex-col justify-between gap-5 border-b border-border pb-8 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-semibold text-brand">管理员后台</p>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-primary sm:text-4xl">用户与权限概览</h1>
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-secondary">查看账号状态、会员权益、每日用量和有效会话，并在同一工作区完成账号管理。</p>
        </div>
        <div className="flex items-center gap-4">
          <button type="button" onClick={() => loadData().catch(() => toast.show('数据刷新失败，请稍后重试', 'error'))} className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand transition-colors hover:text-brand-hover" aria-label="刷新管理员数据"><RefreshCw className="size-4" />刷新</button>
          <Link className="text-sm font-semibold text-brand transition-colors hover:text-brand-hover" to="/account">返回账号中心</Link>
        </div>
      </header>

      <div className="mt-7 grid gap-3 sm:grid-cols-3">
        {stats.map(([label, value, detail], index) => <Card key={String(label)} plain className={index === 0 ? 'savefast-motion-rise' : 'savefast-motion-rise-delay'} innerClassName="border border-border bg-surface p-5 transition-shadow duration-200 hover:shadow-sm"><p className="text-sm text-secondary">{label}</p><p className="mt-2 text-3xl font-bold tracking-tight text-primary">{value}</p><p className="mt-1 text-xs text-muted">{detail}</p></Card>)}
      </div>

      <div className="mt-7 grid items-start gap-5 lg:grid-cols-[minmax(0,1.05fr)_minmax(22rem,0.95fr)]">
        <div className="min-w-0 space-y-5">
          <Card className="savefast-motion-rise" innerClassName="overflow-hidden p-0">
            <div className="flex items-center justify-between gap-3 border-b border-border px-5 py-4"><div><h2 className="font-semibold text-primary">用户目录</h2><p className="mt-1 text-xs text-muted">选择账号后，右侧会显示详情和可用操作。</p></div><UsersRound className="size-5 text-brand" aria-hidden="true" /></div>
            {data.users.length === 0 ? <div className="px-5 py-12 text-center text-sm text-secondary">当前还没有注册用户。</div> : <div className="max-h-[38rem] divide-y divide-border overflow-y-auto">
              {data.users.map((user) => <button key={user.id} type="button" onClick={() => { setSelectedId(user.id); setDeleteConfirmOpen(false); setDeleteConfirmation('') }} className={`group block w-full px-5 py-4 text-left transition-[background-color,transform] duration-200 hover:bg-elevated/70 ${selectedId === user.id ? 'bg-elevated' : ''}`}>
                <div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><p className="truncate font-semibold text-primary transition-colors group-hover:text-brand">{user.username}</p><p className="mt-1 truncate text-xs text-secondary">{user.email}</p></div><div className="shrink-0 text-right"><p className="font-semibold text-brand">{PLAN_LABELS[user.entitlement.plan] ?? user.entitlement.plan}</p><p className="mt-1 text-xs text-muted">最近登录：{dateText(user.last_login_at)}</p></div></div>
                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted"><span>{user.role === 'admin' ? '管理员' : '普通用户'}</span><span className={user.disabled_at ? 'text-danger' : 'text-success'}>{user.disabled_at ? '已禁用' : '正常'}</span><span>{user.email_verified ? '邮箱已验证' : '邮箱未验证'}</span></div>
              </button>)}
            </div>}
          </Card>

          <Card className="savefast-motion-rise-delay" innerClassName="p-5">
            <div className="flex items-center justify-between gap-3"><div><p className="text-sm font-semibold text-brand">当前有效会话</p><p className="mt-1 text-xs text-muted">禁用账号后，其会话会立即从这里移除。</p></div><span className="rounded-full bg-elevated px-2.5 py-1 text-xs font-semibold text-brand">{data.active_sessions.length} 个</span></div>
            {data.active_sessions.length === 0 ? <p className="mt-5 text-sm text-secondary">当前没有有效登录会话。</p> : <div className="mt-5 space-y-3">{data.active_sessions.map((session) => <div key={session.id} className="border-b border-border pb-3 last:border-b-0 last:pb-0"><div className="flex items-center justify-between gap-2"><span className="font-medium text-primary">{session.username}</span><span className="savefast-status-dot text-xs text-success">在线</span></div><p className="mt-1 text-xs text-secondary">{session.email}</p><p className="mt-1 text-xs text-muted">{session.active_session_count} 个会话 · 最近登录 {dateText(session.latest_session_at)}</p></div>)}</div>}
          </Card>
        </div>

        <div className="min-w-0 lg:sticky lg:top-20">
          {selectedUser ? <Card key={selectedUser.id} className="savefast-result-enter" innerClassName="p-5 sm:p-6">
            <div className="flex flex-col justify-between gap-4 border-b border-border pb-5 sm:flex-row sm:items-start"><div><p className="text-sm font-semibold text-brand">账号详情</p><h2 className="mt-1 text-2xl font-bold tracking-tight text-primary">{selectedUser.username}</h2><p className="mt-1 break-all text-sm text-secondary">{selectedUser.email}</p></div><div className="text-left text-sm sm:text-right"><p className="text-secondary">会员：<span className="font-semibold text-primary">{PLAN_LABELS[selectedUser.entitlement.plan] ?? selectedUser.entitlement.plan}</span></p><p className="mt-1 text-secondary">有效期：{dateText(selectedUser.entitlement.expires_at)}</p><p className={`mt-1 font-semibold ${selectedUser.disabled_at ? 'text-danger' : 'text-success'}`}>{selectedUser.disabled_at ? '账号已禁用' : '账号正常'}</p></div></div>
            <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3">{Object.entries(selectedUser.entitlement.usage).map(([key, item]) => <div key={key} className="savefast-interactive-lift rounded-xl border border-border bg-inset p-3"><p className="text-xs text-secondary">{ACTION_LABELS[key] ?? key}</p><p className="mt-1 text-lg font-semibold text-primary">{item.used} / {item.limit}</p><p className="mt-1 text-xs text-muted">剩余 {item.remaining} 次</p></div>)}</div>

            <div className="mt-6 border-t border-border pt-5"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-sm font-semibold text-primary">账号操作</h3><p className="mt-1 text-xs leading-relaxed text-muted">重置密码会撤销现有会话，并向用户发送一次性链接。</p></div>{targetIsAdmin && <span className="rounded-full bg-elevated px-2.5 py-1 text-xs text-muted">管理员账号不可操作</span>}</div>
              {selectedUser.password_reset_required && <p className="mt-3 rounded-lg bg-warning/10 px-3 py-2 text-xs text-warning">该用户已被要求重置密码，完成重置前无法登录。</p>}
              {canOperateSelected && <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" icon={selectedUser.disabled_at ? <ShieldCheck className="size-4" /> : <ShieldOff className="size-4" />} loading={actionLoading === (selectedUser.disabled_at ? 'enable' : 'disable')} disabled={actionLoading !== null} onClick={() => void runAction(selectedUser.disabled_at ? 'enable' : 'disable', selectedUser)}>{selectedUser.disabled_at ? '启用账号' : '禁用账号'}</Button>
                <Button size="sm" variant="secondary" icon={<KeyRound className="size-4" />} loading={actionLoading === 'reset'} disabled={actionLoading !== null} onClick={() => { if (window.confirm(`确定向「${selectedUser.email}」发送密码重置链接吗？`)) void runAction('reset', selectedUser) }}>重置密码</Button>
                <Button size="sm" variant="danger" icon={<Trash2 className="size-4" />} disabled={actionLoading !== null} onClick={() => { setDeleteConfirmOpen(true); setDeleteConfirmation('') }}>删除用户</Button>
              </div>}
              {deleteConfirmOpen && selectedUser && <div className="mt-4 rounded-xl border border-danger/30 bg-danger/5 p-4"><p className="text-sm font-semibold text-danger">确认删除用户？</p><p className="mt-2 text-sm leading-relaxed text-secondary">此操作不可恢复，会同时删除该用户的会话、任务归属、订阅记录、用量记录及下载/总结产物。请输入邮箱确认：<span className="font-semibold text-primary">{selectedUser.email}</span></p><input value={deleteConfirmation} onChange={(event) => setDeleteConfirmation(event.target.value)} className="mt-3 h-10 w-full rounded-xl border border-border bg-inset px-3 text-sm text-primary outline-none transition-colors focus:border-danger" placeholder="输入用户邮箱" aria-label="输入用户邮箱确认删除" /><div className="mt-3 flex justify-end gap-2"><Button size="sm" variant="ghost" disabled={actionLoading !== null} onClick={() => { setDeleteConfirmOpen(false); setDeleteConfirmation('') }}>取消</Button><Button size="sm" variant="danger" loading={actionLoading === 'delete'} disabled={deleteConfirmation.trim().toLowerCase() !== selectedUser.email.toLowerCase() || actionLoading !== null} onClick={() => void deleteUser()}>确认永久删除</Button></div></div>}
            </div>

            <div className="mt-6 border-t border-border pt-5"><h3 className="text-sm font-semibold text-primary">订阅状态</h3>{selectedUser.purchases.length === 0 ? <p className="mt-3 text-sm text-secondary">暂无订阅记录。</p> : <div className="mt-3 space-y-2">{selectedUser.purchases.map((purchase, index) => <div key={`${String(purchase.id ?? index)}`} className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2 text-sm"><span className="text-primary">{String(purchase.plan).toUpperCase()}</span><span className="text-secondary">{purchaseStatus(purchase.status)}</span><span className="text-xs text-muted">{dateText(String(purchase.created_at ?? ''))}</span></div>)}</div>}</div>
          </Card> : <Card className="savefast-result-enter" innerClassName="flex min-h-80 flex-col items-center justify-center p-8 text-center"><UsersRound className="size-8 text-brand" aria-hidden="true" /><h2 className="mt-4 text-lg font-semibold text-primary">选择一个用户</h2><p className="mt-2 max-w-xs text-sm leading-relaxed text-secondary">从左侧用户目录选择账号，查看详情并执行管理操作。</p></Card>}
        </div>
      </div>
    </div>
  </PageShell>
}

export default AdminView
