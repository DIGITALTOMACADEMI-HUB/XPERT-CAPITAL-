import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Field, Msg, Spinner } from '../components/ui'
import { useApp } from '../store'

const TABS = ['dashboard', 'tokens', 'users', 'notifications', 'settings', 'security']

export default function Admin() {
  const { t, isAdmin, setIsAdmin, errMsg } = useApp()
  const [code, setCode] = useState('')
  const [err, setErr] = useState('')
  const [mustChange, setMustChange] = useState(false)
  const [tab, setTab] = useState('dashboard')

  const login = async (e) => {
    e.preventDefault(); setErr('')
    try { const r = await api('/admin/login', { method: 'POST', body: { code } }); setMustChange(r.must_change_password); setIsAdmin(true); setCode(''); if (r.must_change_password) setTab('security') }
    catch (x) { setErr(errMsg(x)) }
  }
  const logout = async () => { await api('/admin/logout', { method: 'POST', body: {} }); setIsAdmin(false) }

  if (!isAdmin) {
    return (
      <form onSubmit={login} className="card mx-auto mt-6 max-w-sm">
        <h1 className="mb-4 text-2xl font-extrabold">🛡️ {t('admin_title')}</h1>
        <Msg>{err}</Msg>
        <Field label={t('admin_code')}><input className="input" type="password" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} required /></Field>
        <button className="btn w-full">{t('admin_login')}</button>
      </form>
    )
  }
  return (
    <div>
      <div className="mb-3 flex items-center justify-between"><h1 className="text-2xl font-extrabold">🛡️ {t('admin_title')}</h1><button className="btn-ghost" onClick={logout}>{t('admin_logout')}</button></div>
      {mustChange && <Msg>{t('admin_must_change')}</Msg>}
      <div className="mb-4 flex gap-1 overflow-x-auto">
        {TABS.map((x) => <button key={x} className={tab === x ? 'btn' : 'btn-ghost'} onClick={() => setTab(x)}>{t('tab_' + x)}</button>)}
      </div>
      {tab === 'dashboard' && <Dashboard />}
      {tab === 'tokens' && <Tokens />}
      {tab === 'users' && <Users />}
      {tab === 'notifications' && <Notifs />}
      {tab === 'settings' && <ContactSettings />}
      {tab === 'security' && <Security onDone={() => setMustChange(false)} />}
    </div>
  )
}

function Dashboard() {
  const { t, fmt, errMsg } = useApp()
  const [s, setS] = useState(null)
  const [msg, setMsg] = useState('')
  const load = useCallback(() => api('/admin/stats').then(setS).catch(() => {}), [])
  useEffect(() => { load() }, [load])
  if (!s) return <Spinner />
  const run = async (job) => { setMsg(''); try { const r = await api('/admin/jobs/run', { method: 'POST', body: { job } }); setMsg(JSON.stringify(r)); load() } catch (x) { setMsg(errMsg(x)) } }
  const rate = s.predictions_evaluated ? `${Math.round((100 * s.predictions_correct) / s.predictions_evaluated)}% (${s.predictions_correct}/${s.predictions_evaluated})` : '—'
  const cards = [['users_total', s.users_total], ['users_active', s.users_active], ['users_blocked', s.users_blocked], ['tokens_active', s.tokens_active],
    ['tokens_expired', s.tokens_expired], ['tokens_available', s.tokens_available], ['matches_analyzed', s.matches_analyzed], ['predictions_published', s.predictions_published], ['hit_rate', rate]]
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">{cards.map(([k, v]) => <div key={k} className="card"><p className="text-xs opacity-70">{t(k)}</p><p className="text-2xl font-extrabold">{v}</p></div>)}</div>
      <div className="card"><h2 className="h2">{t('api_status')}</h2>
        <ul className="space-y-1 text-sm">{Object.entries(s.providers).map(([k, p]) => (
          <li key={k} className="flex flex-wrap justify-between gap-2"><b>{k}</b>
            <span>{p.configured ? '' : `⚠️ ${t('not_configured')} · `}{p.ok === null ? '—' : p.ok ? '🟢' : `🔴 ${p.error || ''}`} · {p.used_today}/{p.limit} {t('used_today')}</span></li>))}</ul>
        <div className="mt-3 flex flex-wrap gap-2">{['refresh', 'selection', 'results'].map((j) => <button key={j} className="btn-ghost" onClick={() => run(j)}>{t('run_' + j)}</button>)}</div>
        {msg && <p className="mt-2 break-all text-xs opacity-70">{msg}</p>}
      </div>
      <div className="card"><h2 className="h2">{t('activity')}</h2>
        <ul className="divide-y divide-slate-200 text-xs dark:divide-navy-700">{s.log.map((l, i) => <li key={i} className="py-1"><b>{l.action}</b> {l.detail} <span className="opacity-60">· {l.ip} · {fmt(l.at)}</span></li>)}</ul></div>
    </div>
  )
}

function Tokens() {
  const { t, fmt, errMsg } = useApp()
  const [items, setItems] = useState(null)
  const [f, setF] = useState({ name: '', general: false, email: '', duration_days: '30', expires_at: '' })
  const [created, setCreated] = useState('')
  const [err, setErr] = useState('')
  const load = useCallback(() => api('/admin/tokens').then((r) => setItems(r.items)), [])
  useEffect(() => { load() }, [load])
  const create = async (e) => {
    e.preventDefault(); setErr(''); setCreated('')
    const body = { name: f.name, general: f.general, email: f.email }
    if (f.expires_at) body.expires_at = f.expires_at; else body.duration_days = f.duration_days
    try { const r = await api('/admin/tokens', { method: 'POST', body }); setCreated(r.token); load() } catch (x) { setErr(errMsg(x)) }
  }
  const patch = async (id, body) => { setErr(''); try { await api(`/admin/tokens/${id}`, { method: 'PATCH', body }); load() } catch (x) { setErr(errMsg(x)) } }
  const del = async (id) => { if (window.confirm(t('confirm_delete'))) { await api(`/admin/tokens/${id}`, { method: 'DELETE' }); load() } }
  const days = (id, sign) => { const n = window.prompt('Jours / days ?', '7'); if (n && Number(n) > 0) patch(id, { extend_days: sign * Number(n) }) }
  const setDate = (id) => { const d = window.prompt('YYYY-MM-DD', ''); if (d) patch(id, { expires_at: d }) }
  return (
    <div className="space-y-4">
      <form className="card grid gap-2 md:grid-cols-2" onSubmit={create}>
        <Msg>{err}</Msg>
        <Field label={t('token_name')}><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></Field>
        <Field label={t('token_email')}><input className="input" type="email" disabled={f.general} value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} placeholder="client@gmail.com" required={!f.general} /></Field>
        <label className="flex items-center gap-2 text-sm md:col-span-2"><input type="checkbox" checked={f.general} onChange={(e) => setF({ ...f, general: e.target.checked })} /> {t('token_general')}</label>
        <Field label={t('duration_days')}><input className="input" type="number" min="1" max="3650" value={f.duration_days} onChange={(e) => setF({ ...f, duration_days: e.target.value })} disabled={!!f.expires_at} /></Field>
        <Field label={t('or_date')}><input className="input" type="date" value={f.expires_at} onChange={(e) => setF({ ...f, expires_at: e.target.value })} /></Field>
        <button className="btn md:col-span-2">{t('create')}</button>
        {created && (
          <div className="rounded-xl bg-emerald-100 p-3 text-sm text-emerald-900 md:col-span-2 dark:bg-emerald-900/40 dark:text-emerald-100">
            {t('token_created')} <code className="block break-all py-1 text-base font-bold">{created}</code>
            <button type="button" className="btn-ghost" onClick={() => navigator.clipboard?.writeText(created)}>{t('copy')}</button>
          </div>)}
      </form>
      {!items ? <Spinner /> : items.map((k) => (
        <div key={k.id} className="card text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <b>{k.name} <span className="font-mono opacity-60">…{k.hint}</span></b>
            <span>{k.general ? t('general') : `${t('personal')} · ${k.email}`} · {k.expired ? `🔴 ${t('expired')}` : k.active ? '🟢' : '⏸️'} · {k.expires_at ? fmt(k.expires_at, false) : t('unlimited')}</span>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            <button className="btn-ghost" onClick={() => days(k.id, 1)}>{t('extend')}</button>
            <button className="btn-ghost" onClick={() => days(k.id, -1)}>{t('reduce')}</button>
            <button className="btn-ghost" onClick={() => setDate(k.id)}>{t('set_expiry')}</button>
            <button className="btn-ghost" onClick={() => patch(k.id, { active: !k.active })}>{k.active ? t('disable') : t('enable')}</button>
            <button className="btn-danger" onClick={() => del(k.id)}>{t('delete')}</button>
          </div>
          {k.users.length > 0 && <p className="mt-2 text-xs opacity-80">{t('users_of_token')}: {k.users.map((u) => `${u.email} (${fmt(u.activated_at)})`).join(' · ')}</p>}
        </div>
      ))}
    </div>
  )
}

function Users() {
  const { t, fmt, errMsg } = useApp()
  const [q, setQ] = useState('')
  const [items, setItems] = useState(null)
  const [err, setErr] = useState('')
  const load = useCallback(() => api('/admin/users?q=' + encodeURIComponent(q)).then((r) => setItems(r.items)), [q])
  useEffect(() => { const id = setTimeout(load, 250); return () => clearTimeout(id) }, [load])
  const patch = async (id, body) => { setErr(''); try { await api(`/admin/users/${id}`, { method: 'PATCH', body }); load() } catch (x) { setErr(errMsg(x)) } }
  const del = async (id) => { if (window.confirm(t('confirm_delete'))) { await api(`/admin/users/${id}`, { method: 'DELETE' }); load() } }
  const exp = (id) => { const d = window.prompt('YYYY-MM-DD', ''); if (d) patch(id, { access_until: d }) }
  return (
    <div className="space-y-3">
      <input className="input" placeholder={t('search_user')} value={q} onChange={(e) => setQ(e.target.value)} />
      <Msg>{err}</Msg>
      {!items ? <Spinner /> : items.map((u) => (
        <div key={u.id} className="card text-sm">
          <div className="flex flex-wrap justify-between gap-2"><b>{u.email}</b><span>{t('st_' + u.status)}</span></div>
          <p className="opacity-80">{t('active_token')}: {u.access ? u.access.token_name : (u.token || t('none'))} · {t('expires_on')}: {u.access ? (u.access.expires_at ? fmt(u.access.expires_at, false) : t('unlimited')) : '—'}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button className="btn-ghost" onClick={() => patch(u.id, { is_blocked: u.status !== 'blocked' })}>{u.status === 'blocked' ? t('unblock') : t('block')}</button>
            <button className="btn-ghost" onClick={() => patch(u.id, { is_suspended: u.status !== 'suspended' })}>{u.status === 'suspended' ? t('reactivate') : t('suspend')}</button>
            <button className="btn-ghost" onClick={() => exp(u.id)}>{t('set_expiry')}</button>
            <button className="btn-danger" onClick={() => del(u.id)}>{t('delete')}</button>
          </div>
        </div>
      ))}
    </div>
  )
}

function Notifs() {
  const { t, fmt, errMsg } = useApp()
  const [f, setF] = useState({ title: '', message: '', email: '', type: 'info' })
  const [hist, setHist] = useState([])
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const load = useCallback(() => api('/admin/notifications').then((r) => setHist(r.items)), [])
  useEffect(() => { load() }, [load])
  const send = async (e) => {
    e.preventDefault(); setErr(''); setOk('')
    try { await api('/admin/notifications', { method: 'POST', body: f }); setOk(t('sent')); setF({ ...f, title: '', message: '' }); load() } catch (x) { setErr(errMsg(x)) }
  }
  return (
    <div className="space-y-4">
      <form className="card" onSubmit={send}>
        <h2 className="h2">{t('send_notification')}</h2><Msg>{err}</Msg><Msg kind="ok">{ok}</Msg>
        <Field label={t('notif_type')}><select className="input" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}>{['info', 'analysis', 'maintenance', 'update', 'expiry', 'warning'].map((x) => <option key={x} value={x}>{t('nt_' + x)}</option>)}</select></Field>
        <Field label={t('notif_title')}><input className="input" maxLength={120} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required /></Field>
        <Field label={t('notif_message')}><textarea className="input" rows={3} maxLength={1000} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} required /></Field>
        <Field label={t('notif_target')}><input className="input" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
        <button className="btn">{t('send')}</button>
      </form>
      <div className="card"><h2 className="h2">{t('notif_history')}</h2>
        <ul className="divide-y divide-slate-200 text-sm dark:divide-navy-700">{hist.map((n) => <li key={n.id} className="py-2"><b>{n.title}</b> <span className="opacity-60">→ {n.target || '*'} · {n.sent_by} · {fmt(n.created_at)}</span><br />{n.message}</li>)}</ul></div>
    </div>
  )
}

function ContactSettings() {
  const { t, errMsg, setSettings } = useApp()
  const [f, setF] = useState(null)
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  useEffect(() => { api('/admin/settings').then(setF) }, [])
  if (!f) return <Spinner />
  const save = async (e) => {
    e.preventDefault(); setErr(''); setOk('')
    try { const r = await api('/admin/settings', { method: 'PUT', body: f }); setF(r); setSettings(r); setOk(t('saved')) } catch (x) { setErr(errMsg(x)) }
  }
  const row = (k, label) => <Field key={k} label={label}><input className="input" value={f[k] || ''} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>
  return (
    <form className="card max-w-xl" onSubmit={save}>
      <Msg>{err}</Msg><Msg kind="ok">{ok}</Msg>
      {row('telegram1', `${t('telegram_channel')} 1`)}{row('telegram2', `${t('telegram_channel')} 2`)}{row('whatsapp', t('whatsapp'))}{row('telegram_contact', t('telegram_contact'))}
      <button className="btn">{t('save')}</button>
    </form>
  )
}

function Security({ onDone }) {
  const { t, errMsg } = useApp()
  const [f, setF] = useState({ current: '', new: '' })
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const save = async (e) => {
    e.preventDefault(); setErr(''); setOk('')
    try { await api('/admin/password', { method: 'POST', body: f }); setOk(t('password_changed')); setF({ current: '', new: '' }); onDone() } catch (x) { setErr(errMsg(x)) }
  }
  return (
    <form className="card max-w-md" onSubmit={save}>
      <h2 className="h2">{t('change_password')}</h2><Msg>{err}</Msg><Msg kind="ok">{ok}</Msg>
      <Field label={t('current_password')}><input className="input" type="password" autoComplete="off" value={f.current} onChange={(e) => setF({ ...f, current: e.target.value })} required /></Field>
      <Field label={t('new_password')}><input className="input" type="password" autoComplete="new-password" minLength={10} value={f.new} onChange={(e) => setF({ ...f, new: e.target.value })} required /></Field>
      <button className="btn">{t('save')}</button>
    </form>
  )
}
