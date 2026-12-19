import { useEffect, useState } from 'react'
import { api } from '../api'
import MatchCard from '../components/MatchCard'
import { Spinner } from '../components/ui'
import { useApp } from '../store'

export default function Matches({ sport = '', title, onlyLocked = false }) {
  const { t } = useApp()
  const [f, setF] = useState({ q: '', status: '', league: '', country: '', date: '' })
  const [q, setQ] = useState('')
  const [data, setData] = useState(null)
  const [err, setErr] = useState(false)

  useEffect(() => { const id = setTimeout(() => setF((p) => ({ ...p, q })), 300); return () => clearTimeout(id) }, [q])

  useEffect(() => {
    const p = new URLSearchParams()
    if (sport) p.set('sport', sport)
    Object.entries(f).forEach(([k, v]) => { if (v) p.set(k, v) })
    setData(null)
    setErr(false)
    api('/matches?' + p.toString()).then(setData).catch(() => setErr(true))
  }, [sport, f])

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const banner = data && { ok: t('daily_ok'), pending: t('daily_pending'), insufficient: t('daily_insufficient') }[data.daily_status]
  const list = data ? (onlyLocked ? data.matches.filter((m) => !m.analyzed) : data.matches) : []

  return (
    <div>
      <h1 className="mb-3 text-2xl font-extrabold">{title || t('today_matches')}</h1>
      {banner && <div className={`mb-3 rounded-xl px-3 py-2 text-sm ${data.daily_status === 'insufficient' ? 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-100' : 'bg-slate-200 dark:bg-navy-700'}`}>{banner}</div>}
      <div className="card mb-4 grid grid-cols-2 gap-2 md:grid-cols-5">
        <input className="input col-span-2 md:col-span-2" placeholder={t('search')} value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" value={f.status} onChange={set('status')} aria-label={t('status')}>
          <option value="">{t('status')}: {t('all')}</option>
          <option value="live">{t('live')}</option><option value="upcoming">{t('upcoming')}</option><option value="finished">{t('finished')}</option>
        </select>
        <select className="input" value={f.league} onChange={set('league')}>
          <option value="">{t('all_leagues')}</option>{data?.leagues.map((l) => <option key={l}>{l}</option>)}
        </select>
        <select className="input" value={f.country} onChange={set('country')}>
          <option value="">{t('all_countries')}</option>{data?.countries.map((c) => <option key={c}>{c}</option>)}
        </select>
        <input type="date" className="input" value={f.date === 'all' ? '' : f.date} onChange={(e) => setF({ ...f, date: e.target.value })} />
        <button className="btn-ghost" onClick={() => setF({ ...f, date: f.date === 'all' ? '' : 'all' })}>{f.date === 'all' ? t('today_matches') : t('all_dates')}</button>
      </div>
      {err && <p className="text-center text-red-600">{t('err_server_error')}</p>}
      {!data && !err && <Spinner />}
      {data && list.length === 0 && <p className="py-8 text-center opacity-70">{t('no_matches')}</p>}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{list.map((m) => <MatchCard key={m.id} m={m} />)}</div>
      <p className="mt-4 text-center text-xs opacity-70">{t('bookmaker_note')}</p>
    </div>
  )
}
