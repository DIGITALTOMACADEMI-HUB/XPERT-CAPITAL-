import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { Bar, Msg, Spinner } from '../components/ui'
import { useApp } from '../store'

const FORM_COLOR = { W: 'bg-emerald-600', D: 'bg-slate-500', L: 'bg-red-600' }

function Section({ title, children }) {
  return <div className="card"><h2 className="h2">{title}</h2>{children}</div>
}

export default function Analysis() {
  const { id } = useParams()
  const { t, tr, fmt, errMsg } = useApp()
  const [a, setA] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { setA(null); setErr(null); api(`/matches/${id}/analysis`).then(setA).catch(setErr) }, [id])

  if (err) {
    const msg = { login_required: t('need_login'), access_required: t('need_access'), analysis_locked: t('analysis_locked_msg') }[err.code] || errMsg(err)
    return (
      <div className="mx-auto max-w-md text-center">
        <Msg>{msg}</Msg>
        {err.code === 'login_required' && <Link className="btn" to="/login">{t('login')}</Link>}
        {err.code === 'access_required' && <Link className="btn" to="/account">{t('activate_title')}</Link>}
        <div className="mt-4"><Link className="underline" to="/">{t('back')}</Link></div>
      </div>
    )
  }
  if (!a) return <Spinner />
  const m = a.match
  const p = a.probabilities
  const football = a.sport === 'football'
  const pickLabel = { 1: t('home_win'), X: t('draw'), 2: t('away_win') }[a.pick_1x2]
  const conf = { high: t('conf_high'), medium: t('conf_medium'), low: t('conf_low') }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link className="text-sm underline" to="/">← {t('back')}</Link>
      <div className="card text-center">
        <p className="text-xs opacity-70">{m.league} · {fmt(m.kickoff)}</p>
        <h1 className="my-2 text-2xl font-extrabold">{m.home} <span className="text-brand">vs</span> {m.away}</h1>
        {a.result?.status === 'finished' && a.result.home != null && <p className="font-bold">{a.result.home} - {a.result.away}</p>}
        <p className="mt-2 text-sm">{t('pick_1x2')} : <b className="rounded-lg bg-brand px-2 py-1 text-white">{pickLabel}</b></p>
      </div>

      <Section title={t(football ? 'pick_1x2' : 'win_prob')}>
        <Bar label={`${t('home_win')} — ${m.home}`} value={p.home} />
        {p.draw !== undefined && <Bar label={t('draw')} value={p.draw} color="bg-slate-500" />}
        <Bar label={`${t('away_win')} — ${m.away}`} value={p.away} color="bg-sky-600" />
      </Section>

      {football ? (
        <>
          <Section title={t('exact_scores')}>
            <div className="grid grid-cols-2 gap-3 text-center">
              {a.exact_scores.map((s) => (
                <div key={s.score} className="rounded-xl bg-slate-100 py-3 dark:bg-navy-900"><div className="text-2xl font-extrabold">{s.score}</div><div className="text-sm opacity-70">{Math.round(s.probability * 1000) / 10}%</div></div>
              ))}
            </div>
          </Section>
          <div className="grid gap-4 sm:grid-cols-2">
            <Section title={`${t('over_under')} ${a.over_under.line}`}>
              <Bar label={`${t('over')} ${a.over_under.line}`} value={a.over_under.over} /><Bar label={`${t('under')} ${a.over_under.line}`} value={a.over_under.under} color="bg-sky-600" />
            </Section>
            <Section title={t('btts')}>
              <Bar label={t('yes')} value={a.btts.yes} /><Bar label={t('no')} value={a.btts.no} color="bg-sky-600" />
            </Section>
          </div>
          <Section title={t('off_def')}>
            <table className="w-full text-sm"><thead><tr className="text-left opacity-70"><th /><th>{m.home} ({t('home_label')})</th><th>{m.away} ({t('away_label')})</th></tr></thead>
              <tbody>
                <tr><td>{t('goals_for')}</td><td>{a.offense_defense.home_for}</td><td>{a.offense_defense.away_for}</td></tr>
                <tr><td>{t('goals_against')}</td><td>{a.offense_defense.home_against}</td><td>{a.offense_defense.away_against}</td></tr>
                <tr><td>{t('xg')}</td><td>{a.xg.home}</td><td>{a.xg.away}</td></tr>
              </tbody></table>
          </Section>
          <Section title={t('form')}>
            {[['home', m.home], ['away', m.away]].map(([k, name]) => (
              <div key={k} className="mb-2 flex items-center gap-2 text-sm"><span className="w-36 truncate">{name}</span>
                {a.form?.[k] ? [...a.form[k]].map((c, i) => <span key={i} className={`inline-flex h-6 w-6 items-center justify-center rounded text-xs font-bold text-white ${FORM_COLOR[c] || 'bg-slate-400'}`}>{c}</span>) : <span className="opacity-60">—</span>}</div>
            ))}
          </Section>
          <Section title={t('h2h')}>
            {a.h2h ? (
              <>
                <p className="mb-2 text-sm">{m.home}: {a.h2h.home_wins} · {t('draw')}: {a.h2h.draws} · {m.away}: {a.h2h.away_wins}</p>
                <ul className="text-sm opacity-80">{a.h2h.matches.slice(0, 5).map((x, i) => <li key={i}>{x.date} — {x.home} {x.hg}-{x.ag} {x.away}</li>)}</ul>
              </>
            ) : <p className="text-sm opacity-70">{t('h2h_none')}</p>}
          </Section>
          <Section title={t('injuries')}>
            {a.injuries ? (a.injuries.items.length ? (
              <ul className="text-sm">{a.injuries.items.map((x, i) => <li key={i}>• {x.player} ({x.team}) — {x.type}{x.reason ? `: ${x.reason}` : ''}</li>)}</ul>
            ) : <p className="text-sm opacity-70">{t('injuries_none')}</p>) : <p className="text-sm opacity-70">{t('injuries_unavailable')}</p>}
            {a.injuries && <p className="mt-1 text-xs opacity-60">{t('sources')}: {a.injuries.source}</p>}
          </Section>
          <Section title={t('players')}><p className="text-sm opacity-70">{t('players_unavailable')}</p></Section>
        </>
      ) : (
        <Section title={t('projected_score')}>
          <p className="text-center text-3xl font-extrabold">{a.projected_score.home} - {a.projected_score.away}</p>
          <p className="mt-1 text-center text-sm opacity-70">{t('projected_total')}: {a.projected_total}</p>
        </Section>
      )}

      <Section title={t('advice')}>
        <div className="grid gap-3 sm:grid-cols-2">
          {a.advice.map((v, i) => (
            <div key={i} className="rounded-xl border border-slate-200 p-3 text-sm dark:border-navy-700">
              <p className="mb-1 text-base font-bold">{i + 1}. {tr(v.market)}</p>
              <p><b>{t('confidence')} :</b> {conf[v.confidence]}{v.probability != null ? ` (${Math.round(v.probability * 100)}%)` : ''}</p>
              <p className="mt-1">{tr(v.justification)}</p>
              <p className="mt-1 opacity-80"><b>{t('risk')} :</b> {tr(v.risk)}</p>
            </div>
          ))}
        </div>
      </Section>
      <Section title={t('explanation')}>
        <p className="text-sm">{tr(a.explanation)}</p>
        <p className="mt-2 text-xs opacity-60">{t('sources')}: {a.data_sources.join(', ')}</p>
      </Section>
      <p className="text-center text-xs opacity-70">{t('disclaimer')}</p>
    </div>
  )
}
