import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Spinner } from '../components/ui'
import { useApp } from '../store'

const ICON = { analysis: '📊', maintenance: '🛠️', update: '🆕', expiry: '⏰', warning: '⚠️', success: '✅', info: 'ℹ️' }

export default function Notifications() {
  const { t, user, fmt, ready } = useApp()
  const [data, setData] = useState(null)
  const load = () => api('/notifications').then(setData).catch(() => setData({ items: [], unread: 0 }))
  useEffect(() => { if (user) load() }, [user])
  if (!ready) return <Spinner />
  if (!user) return <p className="py-8 text-center">{t('login_to_continue')} <Link className="underline" to="/login">{t('login')}</Link></p>
  const readAll = async () => { await api('/notifications/read', { method: 'POST', body: {} }); load() }
  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-3 flex items-center justify-between"><h1 className="text-2xl font-extrabold">{t('notifications')}</h1>
        {data?.unread > 0 && <button className="btn-ghost" onClick={readAll}>{t('mark_read')}</button>}</div>
      {!data && <Spinner />}
      {data?.items.length === 0 && <p className="opacity-70">{t('no_notifications')}</p>}
      <div className="space-y-2">
        {data?.items.map((n) => (
          <div key={n.id} className={`card ${n.is_read ? 'opacity-70' : 'border-brand'}`}>
            <p className="font-semibold">{ICON[n.type] || 'ℹ️'} {n.title}</p>
            <p className="whitespace-pre-line text-sm">{n.message}</p>
            <p className="mt-1 text-xs opacity-60">{fmt(n.created_at)}</p>
          </div>
        ))}
      </div>
    </div>
  )
}
