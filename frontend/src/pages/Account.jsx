import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Field, Msg, Spinner } from '../components/ui'
import { useApp } from '../store'

export default function Account() {
  const { t, user, errMsg, fmt, refresh, ready } = useApp()
  const [token, setToken] = useState('')
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const [log, setLog] = useState([])

  useEffect(() => { if (user) api('/me/access-log').then((r) => setLog(r.items)).catch(() => {}) }, [user])
  if (!ready) return <Spinner />
  if (!user) return <p className="py-8 text-center">{t('login_to_continue')} <Link className="underline" to="/login">{t('login')}</Link></p>

  const activate = async (e) => {
    e.preventDefault(); setErr(''); setOk('')
    try { await api('/token/activate', { method: 'POST', body: { token } }); setOk(t('activated')); setToken(''); await refresh() } catch (x) { setErr(errMsg(x)) }
  }
  const acc = user.access
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-2xl font-extrabold">{t('account')}</h1>
      <div className="card space-y-1 text-sm">
        <p><b>{t('email')} :</b> {user.email}</p>
        <p><b>{t('account_status')} :</b> {t('st_' + user.status)}</p>
        <p><b>{t('active_token')} :</b> {acc ? acc.token_name : t('none')}</p>
        <p><b>{t('expires_on')} :</b> {acc ? (acc.expires_at ? fmt(acc.expires_at) : t('unlimited')) : '—'}</p>
      </div>
      <form className="card" onSubmit={activate}>
        <h2 className="h2">{t('activate_title')}</h2>
        <Msg>{err}</Msg><Msg kind="ok">{ok}</Msg>
        <Field label={t('paste_token')}><input className="input font-mono" value={token} onChange={(e) => setToken(e.target.value)} placeholder="XC-…" required /></Field>
        <button className="btn">{t('activate')}</button>
      </form>
      <div className="card">
        <h2 className="h2">{t('access_history')}</h2>
        {log.length === 0 ? <p className="text-sm opacity-70">{t('no_history')}</p> : (
          <ul className="divide-y divide-slate-200 text-sm dark:divide-navy-700">
            {log.map((l, i) => <li key={i} className="flex justify-between gap-2 py-2"><span>{l.home} – {l.away}</span><span className="opacity-70">{fmt(l.at)}</span></li>)}
          </ul>
        )}
      </div>
    </div>
  )
}
