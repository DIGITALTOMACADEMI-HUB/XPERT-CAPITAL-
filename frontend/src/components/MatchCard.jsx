import { Link } from 'react-router-dom'
import { useApp } from '../store'
import { StatusBadge } from './ui'

export default function MatchCard({ m }) {
  const { t, fmt } = useApp()
  const showScore = m.status === 'live' || m.status === 'finished'
  return (
    <div className="card">
      <div className="mb-2 flex items-center justify-between text-xs opacity-80">
        <span>{m.sport === 'football' ? '⚽' : '🏀'} {m.league || '—'}{m.country ? ` · ${m.country}` : ''}</span>
        <StatusBadge status={m.status} />
      </div>
      <div className="flex items-center justify-between gap-2 font-semibold">
        <span className="flex-1 text-left">{m.home}</span>
        <span className="rounded-lg bg-slate-100 px-2 py-1 text-sm dark:bg-navy-900">{showScore && m.home_score != null ? `${m.home_score} - ${m.away_score}` : 'vs'}</span>
        <span className="flex-1 text-right">{m.away}</span>
      </div>
      <p className="mt-2 text-sm opacity-80">{fmt(m.kickoff)}</p>
      <div className="mt-3">
        {m.analyzed ? (
          <Link to={`/match/${m.id}`} className="btn w-full">✅ {t('view_analysis')}</Link>
        ) : (
          <div className="rounded-xl border border-dashed border-slate-300 py-2 text-center text-xs font-bold tracking-wide text-slate-500 dark:border-navy-700">🔒 {t('locked')}</div>
        )}
      </div>
    </div>
  )
}
